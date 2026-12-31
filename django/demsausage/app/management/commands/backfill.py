import itertools
import json
import re
import time
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from demsausage.app.models import Elections
from demsausage.app.sausage import publish_keys
from demsausage.app.sausage.elections import PERTH
from demsausage.app.sausage.polling_places import get_active_polling_place_queryset
from demsausage.app.sausage.publishing import (
    Sink,
    _api_json_bytes,
    _build_stats,
    elections_in_publish_order,
    ensure_map_images,
    get_sink,
    publish_election,
)
from demsausage.app.serializers import (
    ElectionsSerializer,
    PollingPlacesFlatJSONSerializer,
    PollingPlacesGeoJSONSerializer,
)

# The most changed paths a --diff report lists per file; the count is exact.
MAX_DIFF_PATHS = 20


class Command(BaseCommand):
    help = (
        "Publish every public election once, synchronously, through the sink "
        "named on the command line, current elections first (A17). Elections "
        "already up to date are skipped unless --force is given. With --diff, "
        "publishes nothing and compares the /api/0.1 compat copies with the "
        "removed views' responses instead (A27)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--sink",
            required=True,
            choices=["local", "s3"],
            help=(
                "Where to publish: the local folder or the S3 bucket in settings. "
                "Must match PUBLISH_SINK."
            ),
        )
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            "--force",
            action="store_true",
            help="Publish even when published_version >= data_version.",
        )
        mode.add_argument(
            "--diff",
            action="store_true",
            help=(
                "Publish nothing; compare each compat copy in the sink with "
                "the removed view's response and print a JSON report."
            ),
        )
        parser.add_argument("--json", action="store_true", help="Output JSON lines.")

    def handle(self, *args, **options):
        """
        Publish each non-hidden, non-test election in turn with
        publish_election(), carrying on past failures.

        Every public election also gets its map images (ensure_map_images()):
        the fallback card if the sink has no image, and the current copy for
        the primary, even when its publish is skipped as up to date. That
        keeps the home page's og:image and the current_map_image/ check
        working if the first screenshot after the flip fails.

        Prints one line per election (the publish's log record, or a skipped
        or failed record), then a summary with each election's time. Exits
        non-zero if any election failed; a re-run publishes nothing new
        unless --force is given.
        """
        # Publish state (published_version, published_at) is shared by every
        # sink, so a backfill to another sink would leave the worker's sink
        # skipped as up to date, or listing folders it doesn't have.
        if options["sink"] != settings.PUBLISH_SINK:
            raise CommandError(
                f"--sink {options['sink']} doesn't match PUBLISH_SINK "
                f"{settings.PUBLISH_SINK!r}; publish state is shared by both."
            )
        sink = get_sink(options["sink"])
        if options["diff"]:
            self._diff(sink, options)
            return

        elections = elections_in_publish_order().filter(is_hidden=False, is_test=False)
        started = time.monotonic()
        results = []

        for election in elections:
            election_started = time.monotonic()
            try:
                record = publish_election(
                    election.id, force=options["force"], sink=sink
                )
                if record is None:
                    ensure_map_images(election, sink)
                    record = {"event": "publish_skipped", "election_id": election.id}
            # Carry on with the rest. A failed publish is also logged and kept
            # in last_publish_error by publish_election().
            except Exception as err:
                record = {
                    "event": "publish_failed",
                    "election_id": election.id,
                    "error": f"{type(err).__name__}: {err}",
                }
            record.setdefault("total", round(time.monotonic() - election_started, 3))
            results.append(record)
            self._write(options["json"], record)

        failed = [r["election_id"] for r in results if r["event"] == "publish_failed"]
        summary = {
            "event": "backfill",
            "sink": options["sink"],
            "force": options["force"],
            "elections": [
                {
                    "election_id": r["election_id"],
                    "event": r["event"],
                    "total": r["total"],
                }
                for r in results
            ],
            "failed": failed,
            "total": round(time.monotonic() - started, 3),
        }
        self._write(options["json"], summary)

        if failed:
            raise CommandError(
                "Backfill failed for elections " + ", ".join(str(i) for i in failed)
            )

    def _diff(self, sink: Sink, options: dict) -> None:
        """
        Print the --diff report (diff_compat_copies()) as one JSON line with
        --json, or indented without. Exits non-zero if anything differs.
        """
        report = {"event": "backfill_diff", "sink": options["sink"]}
        report.update(diff_compat_copies(sink))
        self.stdout.write(json.dumps(report, indent=None if options["json"] else 2))

        if report["differences"]:
            raise CommandError(
                f"{len(report['differences'])} compat copies differ from the removed views"
            )

    def _write(self, as_json: bool, record: dict) -> None:
        """Print a record as one JSON line, or as a short line of text."""
        if as_json:
            self.stdout.write(json.dumps(record))
        elif record["event"] == "backfill":
            self.stdout.write(
                f"Backfilled {len(record['elections'])} elections in "
                f"{record['total']}s; {len(record['failed'])} failed."
            )
        else:
            detail = f": {record['error']}" if "error" in record else ""
            self.stdout.write(
                f"Election {record['election_id']}: {record['event']} in "
                f"{record['total']}s{detail}"
            )


def diff_compat_copies(sink: Sink) -> dict:
    """
    Compare every compat copy in `sink` with the response the old view gave
    for the same request (A27), so the switchover can check them against
    Django. A25 removed those views and their routes; the old responses are
    rebuilt from the views' own queries and serializers (removed_*_view()).

    Each old response is put through the differences documented in
    build_compat_copies() (booths in id order, no `stall_source`, no test
    elections in `elections/public/`, `elections/upcoming/`'s date bounds),
    rendered as the copy was (_api_json_bytes()) and compared byte for byte.

    Public, non-test elections are compared on their map, export and stats
    copies; any of those copies left for a hidden, test or deleted election
    is reported as unexpected. Map images aren't compared: the views render
    them on request.

    Args:
        sink: where the copies were published.

    Returns:
        {"files_compared": n, "differences": [...]}. Each difference has the
        storage `key`, a `difference` ("missing", "unexpected" or "changed")
        and, for a changed file, `paths_count` and up to MAX_DIFF_PATHS
        changed `paths` (e.g. "features[id=12].properties.stall"). Values are
        never reported, only where they differ.
    """
    # The upcoming view read the real clock too.
    now = timezone.now()
    checks = itertools.chain(
        itertools.chain.from_iterable(
            _election_checks(election, sink)
            for election in Elections.objects.order_by("id")
        ),
        _deleted_election_checks(sink),
        _election_list_checks(sink, now),
    )

    # Checked one at a time, so only one election's bodies are held at once.
    compared = 0
    differences = []
    for key, live, published in checks:
        compared += 1
        difference = _difference(key, live, published)
        if difference is not None:
            differences.append(difference)

    return {"files_compared": compared, "differences": differences}


def _difference(key: str, live: bytes | None, published: bytes | None) -> dict | None:
    """
    Return how a published copy differs from its expected body, or None if it doesn't.

    live is the expected body, or None where no copy should exist.
    """
    if published == live:
        return None
    if live is None:
        return {"key": key, "difference": "unexpected"}
    if published is None:
        return {"key": key, "difference": "missing"}

    paths = _changed_paths(json.loads(published), json.loads(live))
    return {
        "key": key,
        "difference": "changed",
        "paths_count": len(paths),
        "paths": paths[:MAX_DIFF_PATHS],
    }


def _election_checks(election: Elections, sink: Sink):
    """
    Yield (key, expected body, published body) for an election's map, export and stats copies.

    A hidden or test election should have none, so each is expected to be None.
    """
    map_key = publish_keys.COMPAT_MAP.format(election_id=election.id)
    export_key = publish_keys.COMPAT_EXPORT.format(election_id=election.id)
    stats_key = publish_keys.COMPAT_STATS.format(election_id=election.id)
    if election.is_hidden or election.is_test:
        for key in (map_key, export_key, stats_key):
            yield key, None, sink.get(key)
        return

    geojson = removed_map_view(election.id)
    geojson["features"].sort(key=lambda feature: feature["id"])
    yield map_key, _api_json_bytes(geojson), sink.get(map_key)

    rows = removed_export_view(election.id)
    rows.sort(key=lambda row: row["id"])
    for row in rows:
        row.pop("stall_source", None)
    yield export_key, _api_json_bytes(rows), sink.get(export_key)

    # The stats view's response is copied as it is; the view now needs a
    # login, so it's built as the publish builds it. No stats means no
    # copy, and so does a stats error (the view's 500).
    stats = _build_stats(election)
    yield stats_key, stats, sink.get(stats_key)


def _deleted_election_checks(sink: Sink):
    """
    Yield (key, None, published body) for each copy left for a deleted election.

    Nothing removes them, so they'd still be served. publish_keys builds every
    key from an int id, so this is exact.
    """
    election_ids = set(Elections.objects.values_list("id", flat=True))
    templates = (
        publish_keys.COMPAT_MAP,
        publish_keys.COMPAT_EXPORT,
        publish_keys.COMPAT_STATS,
    )
    patterns = [
        re.compile(re.escape(t).replace(re.escape("{election_id}"), r"(\d+)") + "$")
        for t in templates
    ]
    for key in sink.list("api/0.1/"):
        for pattern in patterns:
            match = pattern.match(key)
            if match and int(match.group(1)) not in election_ids:
                yield key, None, sink.get(key)


def _election_list_checks(sink: Sink, now):
    """Yield (key, expected body, published body) for the two election list copies."""
    key = publish_keys.COMPAT_ELECTIONS_PUBLIC
    public = removed_elections_public_view()
    yield key, _api_json_bytes([e for e in public if not e["is_test"]]), sink.get(key)

    # The view listed hidden elections up to 12 weeks out with no lower bound;
    # the copy lists them from its publish day on with no upper bound. Compare
    # both on the entries in the window they share, from today (Perth) to 12
    # weeks out, read from each entry: any other stale entry still shows.
    bound = now + timedelta(weeks=12)
    today = now.astimezone(PERTH).date()

    def in_window(entries: list[dict]) -> list[dict]:
        days = [parse_datetime(e["election_day"]) for e in entries]
        return [
            e
            for e, day in zip(entries, days)
            if day <= bound and day.astimezone(PERTH).date() >= today
        ]

    key = publish_keys.COMPAT_ELECTIONS_UPCOMING
    copy = sink.get(key)
    if copy is not None:
        # Filtered and re-rendered, so it's compared on the same window.
        copy = _api_json_bytes(in_window(json.loads(copy)))
    upcoming = in_window(removed_elections_upcoming_view(now))
    yield key, _api_json_bytes(upcoming), copy


def _as_response_json(data):
    """Return serializer `data` as a view's response would parse: rendered, then loaded."""
    return json.loads(_api_json_bytes(data))


def removed_map_view(election_id: int) -> dict:
    """Return what the removed `map/?election_id=` view returned (A25), parsed."""
    booths = get_active_polling_place_queryset().filter(election_id=election_id)
    return _as_response_json(PollingPlacesGeoJSONSerializer(booths, many=True).data)


def removed_export_view(election_id: int) -> list:
    """Return what the removed `export/?election_id=` view returned (A25), parsed."""
    booths = get_active_polling_place_queryset().filter(election_id=election_id)
    return _as_response_json(PollingPlacesFlatJSONSerializer(booths, many=True).data)


def removed_elections_public_view() -> list:
    """Return what the removed `elections/public/` view returned (A25), parsed."""
    elections = Elections.objects.filter(is_hidden=False).order_by("-election_day")
    return _as_response_json(ElectionsSerializer(elections, many=True).data)


def removed_elections_upcoming_view(now) -> list:
    """
    Return what the removed `elections/upcoming/` view returned at `now`
    (A25), parsed: hidden, non-test elections up to 12 weeks out.
    """
    elections = Elections.objects.filter(
        is_hidden=True, is_test=False, election_day__lte=now + timedelta(weeks=12)
    ).order_by("-election_day")
    return _as_response_json(ElectionsSerializer(elections, many=True).data)


def _changed_paths(published, live, path: str = "") -> list[str]:
    """
    Return where two parsed JSON documents differ, as paths.

    Lists of objects that all have an `id` are matched by id (`[id=12]`), so
    a missing or extra booth is one path rather than a shift of every index;
    other lists are matched by index.

    >>> _changed_paths({"a": [{"id": 1, "b": 2}]}, {"a": [{"id": 1, "b": 3}]})
    ['a[id=1].b']
    """
    if isinstance(published, dict) and isinstance(live, dict):
        return _changed_dict_paths(published, live, path)
    if isinstance(published, list) and isinstance(live, list):
        return _changed_list_paths(published, live, path)

    # By type too: in Python True == 1, but a bool turning into a number is a
    # change.
    if type(published) is type(live) and published == live:
        return []
    return [path]


def _changed_dict_paths(published: dict, live: dict, path: str) -> list[str]:
    """Return where two dicts differ, key by key in key order (see _changed_paths())."""
    paths = []
    for key in sorted(published.keys() | live.keys()):
        child = f"{path}.{key}" if path else key
        paths += _changed_child(published, live, key, child)
    return paths


def _changed_list_paths(published: list, live: list, path: str) -> list[str]:
    """
    Return where two lists differ, sorted (see _changed_paths()).

    Matched by `id` when every item in both is an object with one, else by index.
    """
    published_items, live_items = _items_by_id(published), _items_by_id(live)
    if published_items is None or live_items is None:
        published_items = {str(i): item for i, item in enumerate(published)}
        live_items = {str(i): item for i, item in enumerate(live)}

    paths = []
    for key in published_items.keys() | live_items.keys():
        paths += _changed_child(published_items, live_items, key, f"{path}[{key}]")
    return sorted(paths)


def _changed_child(published: dict, live: dict, key: str, child: str) -> list[str]:
    """Return where one entry differs: its own changes, or `child` if one side lacks it."""
    if key in published and key in live:
        return _changed_paths(published[key], live[key], child)
    return [child]


def _items_by_id(items: list) -> dict | None:
    """Key a list's items by `id=<id>`, or return None if any item has no id."""
    if all(isinstance(item, dict) and "id" in item for item in items):
        return {f"id={item['id']}": item for item in items}
    return None
