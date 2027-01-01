# Postponed annotations: the sinks define a `list` method, which would
# otherwise shadow the builtin in later `-> list[str]` annotations.
from __future__ import annotations

import io
import json
import os
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol

import boto3
import brotli
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, transaction
from django.db.models import Case, Exists, F, OuterRef, Q, QuerySet, When
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont
from redis.exceptions import RedisError
from rest_framework.renderers import JSONRenderer

from demsausage.app.enums import StallStatus
from demsausage.app.models import Elections, PollingPlaces, Stalls
from demsausage.app.sausage import publish_keys
from demsausage.app.sausage.discord import send_discord_webhook_message
from demsausage.app.sausage.elections import PERTH, get_polling_date
from demsausage.app.sausage.polling_places import get_active_polling_place_queryset
from demsausage.app.sausage.sausagelytics import get_sausagelytics
from demsausage.app.serializers import (
    ElectionsSerializer,
    NomsBooleanJSONField,
    PollingPlacesGeoJSONSerializer,
)
from demsausage.app.webdriver import get_map_screenshot
from demsausage.rq.jobs import (
    task_generate_election_map_screenshot,
    task_regenerate_cached_election_data,
)
from demsausage.util import get_url_safe_election_name, make_logger

logger = make_logger(__name__)

# One Cache-Control per file class (doc 15 §4.1, rounds 144, 158). Never
# no-cache, must-revalidate, s-maxage or no-transform: they stop stale serving
# or Cloudflare's decompression of brotli files.
CACHE_IMMUTABLE = "public, max-age=31536000, immutable"
CACHE_SHORT = "public, max-age=5, stale-while-revalidate=30, stale-if-error=86400"

JSON_CONTENT_TYPE = "application/json"
PNG_CONTENT_TYPE = "image/png"

# The site's logo, drawn on the branded fallback card (doc 15 §4.5).
LOGO_PATH = Path(__file__).resolve().parents[2] / "static_maps" / "logo.png"
FALLBACK_CARD_SIZE = (1200, 630)
# The site's primary purple (public-redesign/src/app/ui/theme.ts).
FALLBACK_CARD_TEXT_COLOUR = "#6740b4"

# Round 65: the third failed render in a row raises one Discord alarm.
MAP_IMAGE_ALARM_FAILURES = 3

# `last_publish_error` between listing a new version and finishing the run. If the
# worker is killed there, it stays, so the retry runs again instead of skipping.
PUBLISH_UNFINISHED = "The last publish started but didn't finish"

# About 100 booths per card file (doc 15 §4.1, rounds 83, 131).
CARD_FILE_SIZE = 100

# Round 134: a version folder goes once its successor is more than 24 hours
# old, so tabs still on it keep their card files for a day.
PRUNE_AFTER = timedelta(hours=24)

# A version folder's name, v{n}-{yyyymmddHHMMSS} (round 158).
VERSION_FOLDER_NAME = re.compile(r"^v(\d+)-(\d{14})$")


class Sink(Protocol):
    """
    Where published files go: a local folder (dev, tests) or S3 (doc 15 §5.2).

    Keys are bucket-relative, with no leading slash (`publish_keys`).
    """

    def put(
        self,
        key: str,
        body: bytes,
        content_type: str,
        cache_control: str,
        content_encoding: str | None = None,
    ) -> None:
        """Write `body` at `key`, replacing any existing file in one step."""

    def get(self, key: str) -> bytes | None:
        """Return the file at `key`, or None if there isn't one."""

    def delete(self, key: str) -> None:
        """Delete the file at `key`; a missing file is not an error."""

    def delete_folder(self, folder: str) -> None:
        """Delete every file under `folder`, a key prefix ending in "/"."""

    def list(self, prefix: str) -> list[str]:
        """Return every key starting with `prefix`, sorted."""

    def list_folders(self, prefix: str) -> list[str]:
        """
        Return the names of the folders directly under `prefix`, sorted.

        Pruning lists an election's version folders this way, so it reads one
        name per version rather than every file of a day's versions.
        """


class LocalFolderSink:
    """
    A sink that writes files under a folder, for dev and tests.

    Headers aren't stored: the dev nginx sets them by path, as production's
    objects carry them (nginx/nginx/docker.https.dev.conf).

    Example:
        sink = LocalFolderSink("/publish")
        sink.put("data/elections.json", b"[]", "application/json", CACHE_SHORT)
    """

    def __init__(self, root: str) -> None:
        self.root = root

    def _path(self, key: str) -> str:
        return os.path.join(self.root, key)

    def put(
        self,
        key: str,
        body: bytes,
        content_type: str,
        cache_control: str,
        content_encoding: str | None = None,
    ) -> None:
        path = self._path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)

        # Write a temporary file and rename it over the old one, so a reader
        # sees the old file or the new one, as with an S3 PUT.
        fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(fd, "wb") as f:
            f.write(body)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)

    def get(self, key: str) -> bytes | None:
        try:
            with open(self._path(key), "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def delete(self, key: str) -> None:
        path = self._path(key)
        try:
            os.remove(path)
        except FileNotFoundError:
            return

        # Remove folders left empty, as S3 has no empty folders, so
        # `list_folders` doesn't report a pruned version.
        root = os.path.normpath(self.root)
        folder = os.path.dirname(os.path.normpath(path))
        while folder != root and not os.listdir(folder):
            os.rmdir(folder)
            folder = os.path.dirname(folder)

    def delete_folder(self, folder: str) -> None:
        for key in self.list(folder):
            self.delete(key)

    def list(self, prefix: str) -> list[str]:
        keys = []
        for dirpath, _, filenames in os.walk(self.root):
            for filename in filenames:
                key = os.path.relpath(os.path.join(dirpath, filename), self.root)
                if key.startswith(prefix):
                    keys.append(key)
        return sorted(keys)

    def list_folders(self, prefix: str) -> list[str]:
        try:
            entries = os.scandir(self._path(prefix))
        except FileNotFoundError:
            return []
        with entries:
            return sorted(entry.name for entry in entries if entry.is_dir())


class S3Sink:
    """
    A sink that writes objects to an S3 bucket, with boto3's default
    credential chain (doc 16 row 5). `prefix` is empty in both environments
    (round 158).
    """

    def __init__(self, bucket: str, prefix: str = "") -> None:
        self.bucket = bucket
        self.prefix = prefix
        self.client = boto3.client("s3")

    def put(
        self,
        key: str,
        body: bytes,
        content_type: str,
        cache_control: str,
        content_encoding: str | None = None,
    ) -> None:
        extra = {"ContentEncoding": content_encoding} if content_encoding else {}
        self.client.put_object(
            Bucket=self.bucket,
            Key=self.prefix + key,
            Body=body,
            ContentType=content_type,
            CacheControl=cache_control,
            **extra,
        )

    def get(self, key: str) -> bytes | None:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self.prefix + key)
        except self.client.exceptions.NoSuchKey:
            return None
        return response["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self.prefix + key)

    def delete_folder(self, folder: str) -> None:
        # 1,000 files a request, S3's limit: one at a time, a busy day's old
        # versions could outlast the publish job's 90 seconds.
        keys = self.list(folder)
        for start in range(0, len(keys), 1000):
            batch = [{"Key": self.prefix + k} for k in keys[start : start + 1000]]
            response = self.client.delete_objects(
                Bucket=self.bucket, Delete={"Objects": batch, "Quiet": True}
            )
            # Files S3 couldn't delete are in the response, not an exception.
            if response.get("Errors"):
                raise OSError(f"S3 couldn't delete {response['Errors'][0]}")

    def list(self, prefix: str) -> list[str]:
        keys = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=self.prefix + prefix):
            keys.extend(
                item["Key"][len(self.prefix) :] for item in page.get("Contents", [])
            )
        return sorted(keys)

    def list_folders(self, prefix: str) -> list[str]:
        names = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(
            Bucket=self.bucket, Prefix=self.prefix + prefix, Delimiter="/"
        ):
            # Each common prefix is "{prefix}{name}/".
            names.extend(
                item["Prefix"][len(self.prefix + prefix) : -1]
                for item in page.get("CommonPrefixes", [])
            )
        return sorted(names)


def get_sink(name: str | None = None) -> Sink:
    """
    Return a sink by name: "local" (`PUBLISH_LOCAL_FOLDER`) or "s3"
    (`PUBLISH_S3_BUCKET`, `PUBLISH_S3_PREFIX`).

    Args:
        name: the sink to use; defaults to the `PUBLISH_SINK` setting. The
            backfill names it on the command line (A17, doc 16 row 9).
    """
    name = name or settings.PUBLISH_SINK
    if name == "s3":
        return S3Sink(settings.PUBLISH_S3_BUCKET, settings.PUBLISH_S3_PREFIX)
    if name == "local":
        return LocalFolderSink(settings.PUBLISH_LOCAL_FOLDER)
    # A typo mustn't publish to a local folder and mark the election published.
    raise ImproperlyConfigured(f"Unknown PUBLISH_SINK {name!r}")


def elections_in_publish_order() -> QuerySet[Elections]:
    """
    Return every election in the order bulk publishes run: the primary first,
    then by polling day, newest first, so current elections come before past
    ones (`republish_all`, A14; `backfill`, A17).
    """
    return Elections.objects.order_by("-is_primary", "-election_day")


def queue_election_publish(election_id: int) -> None:
    """
    Queue a publish of an election once the current transaction commits (A11).

    After commit, the callback bumps the election's `data_version`, stamps
    `data_changed_at` and enqueues `task_regenerate_cached_election_data`, so the
    job always reads committed data. If the transaction rolls back, nothing
    happens. Outside a transaction the callback runs straight away.

    `data_changed_at` is when the oldest unpublished change was made: it's only
    stamped when nothing is waiting already, so a stuck publisher shows a lag
    that keeps growing however many changes arrive.

    If Redis is down the change is already saved, so the error goes to Sentry
    rather than failing the request. The election stays behind until its next
    change, or `republish_all`.

    The bump happens after commit rather than inside the caller's transaction:
    an update inside would row-lock the election until the caller commits, and
    `approve` (which sends email) and the loader (one long transaction) would
    then block every other approval for that election. The cost is at most one
    extra publish.

    Calling it several times in one transaction queues one callback per
    election (an approval can change both the noms and the stall, A15); across
    transactions, the job queue's deduplication (same job name) keeps it to one
    waiting job.

    Args:
        election_id: the `Elections` row to publish.

    Example:
        with transaction.atomic():
            stall.save()
            queue_election_publish(stall.election_id)
    """

    # One callback per election per transaction. A rolled-back savepoint's
    # callbacks are dropped from run_on_commit, so they don't count.
    pending = transaction.get_connection().run_on_commit
    if any(getattr(func, "election_id", None) == election_id for _, func, _ in pending):
        return

    def bump_and_enqueue() -> None:
        nothing_waiting = Q(data_version__lte=F("published_version")) | Q(
            data_changed_at=None
        )
        Elections.objects.filter(id=election_id).update(
            data_version=F("data_version") + 1,
            data_changed_at=Case(
                When(nothing_waiting, then=timezone.now()),
                default=F("data_changed_at"),
            ),
        )
        try:
            task_regenerate_cached_election_data.delay(election_id=election_id)
        except RedisError:
            logger.exception("Couldn't queue a publish of election %s", election_id)

    bump_and_enqueue.election_id = election_id
    transaction.on_commit(bump_and_enqueue)


def _folder_parts(election_id: int, version: int, published_at: datetime) -> dict:
    """Return the placeholders of a version folder's key templates."""
    return {
        "election_id": election_id,
        "version": version,
        "timestamp": published_at.astimezone(timezone.utc).strftime(
            publish_keys.VERSION_FOLDER_TIMESTAMP_FORMAT
        ),
    }


def version_folder(election_id: int, version: int, published_at: datetime) -> str:
    """
    Return an election version's folder key, `data/{id}/v{n}-{yyyymmddHHMMSS}/`.

    The time part is the UTC publish time (round 158): a staging refresh copies
    production's version numbers, so `v{n}` alone could name different content
    under a one-year cache.

    Example:
        >>> version_folder(58, 143, datetime(2027, 1, 16, 9, 30, 12, tzinfo=timezone.utc))
        'data/58/v143-20270116093012/'
    """
    return publish_keys.VERSION_FOLDER.format(
        **_folder_parts(election_id, version, published_at)
    )


def _to_json_bytes(data) -> bytes:
    # Deterministic output (doc 15 §4.1): sorted keys, no whitespace.
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


# Threads that compress a publish's points and card files.
COMPRESS_WORKERS = 4


def _brotli_json_bytes(data) -> bytes:
    # Round 125: the site's points and card files are stored as brotli-11 only.
    return brotli.compress(_to_json_bytes(data), quality=11)


def _point_geometry(booth: PollingPlaces) -> dict:
    """Return a booth's location as a GeoJSON Point, rounded to 6 decimal places."""
    return {
        "type": "Point",
        "coordinates": [round(booth.geom.x, 6), round(booth.geom.y, 6)],
    }


def _hilbert_index(x: int, y: int, order: int = 16) -> int:
    """
    Return the position of grid cell (x, y) along a Hilbert curve over a
    2**order square grid, so booths close on the curve are close on the map.

    Example:
        >>> [_hilbert_index(x, y, order=1) for x, y in [(0, 0), (0, 1), (1, 1), (1, 0)]]
        [0, 1, 2, 3]
    """
    d = 0
    s = 1 << (order - 1)
    while s > 0:
        rx = 1 if x & s else 0
        ry = 1 if y & s else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x = s - 1 - x
                y = s - 1 - y
            x, y = y, x
        s >>= 1
    return d


def _booth_hilbert_index(booth: PollingPlaces) -> int:
    """Return a booth's Hilbert index on a 65,536-cell grid of longitude and latitude."""
    x = int((booth.geom.x + 180) / 360 * 65535)
    y = int((booth.geom.y + 90) / 180 * 65535)
    return _hilbert_index(x, y)


def _published_booths(election_id: int) -> list[PollingPlaces]:
    """
    Return an election's active booths, ordered by id, with their stall and
    `has_approved_subs` (one annotated `Exists`, doc 15 §4.1).

    `has_approved_subs` keeps today's meaning (`PollingPlacesSerializerForLookup`):
    some version of a stall now at the booth was approved at some point.
    """
    approved_subs = Stalls.history.filter(
        status=StallStatus.APPROVED,
        id__in=Stalls.objects.filter(polling_place_id=OuterRef(OuterRef("id"))).values(
            "id"
        ),
    )
    return list(
        get_active_polling_place_queryset()
        .filter(election_id=election_id)
        .annotate(has_approved_subs=Exists(approved_subs))
        .order_by("id")
    )


def _point_feature(booth: PollingPlaces, cf: str) -> dict:
    """
    Return a booth's feature in the points file: today's `/api/0.1/map/`
    properties (`PollingPlacesGeoJSONSerializer`) plus `cf`, its card file key
    (round 127).
    """
    stall = booth.noms
    return {
        "type": "Feature",
        "id": booth.id,
        "geometry": _point_geometry(booth),
        "properties": {
            # Today's map noms: true flags only, free_text as true.
            "noms": (
                None
                if stall is None or stall.deleted
                else NomsBooleanJSONField().to_representation(stall.noms)
            ),
            "name": booth.name,
            "premises": booth.premises,
            "state": booth.state,
            "ec_id": booth.ec_id,
            "cf": cf,
        },
    }


def _card(booth: PollingPlaces) -> dict:
    """
    Return a booth's card: every field the card UI reads, and nothing else
    (doc 15 §4.1, round 60). Never `stall.source` (round 54).
    """
    stall = booth.noms
    return {
        "name": booth.name,
        "premises": booth.premises,
        "state": booth.state,
        "geom": _point_geometry(booth),
        "address": booth.address,
        "divisions": booth.divisions,
        "entrance_desc": booth.entrance_desc,
        "booth_info": booth.booth_info,
        "wheelchair_access": booth.wheelchair_access,
        # The card reads its length, so it's always a string.
        "wheelchair_access_description": booth.wheelchair_access_description or "",
        "chance_of_sausage": booth.chance_of_sausage,
        "has_approved_subs": booth.has_approved_subs,
        "stall": (
            None
            if stall is None or stall.deleted
            else {
                "noms": stall.noms,
                "name": stall.name,
                "description": stall.description,
                "opening_hours": stall.opening_hours,
                "website": stall.website,
            }
        ),
    }


def build_points_and_cards(booths: list[PollingPlaces]) -> tuple[dict, dict]:
    """
    Build an election's points file and card files (A15, doc 15 §4.1).

    Booths are put in Hilbert-curve order and cut into card files of
    `CARD_FILE_SIZE`, so a map view needs only a few files. Each booth's
    point carries its card file's key, `cf` ("0", "1", ...).

    Args:
        booths: the election's booths from `_published_booths()`.

    Returns:
        (points, cards): the points FeatureCollection, with features in id
        order, and a dict of card file key to `{booth id: card}`.
    """
    # Sorting by id first breaks Hilbert ties the same way every time.
    ordered = sorted(booths, key=lambda b: (_booth_hilbert_index(b), b.id))
    cf_of = {booth.id: str(i // CARD_FILE_SIZE) for i, booth in enumerate(ordered)}

    cards: dict[str, dict] = {}
    for booth in ordered:
        cards.setdefault(cf_of[booth.id], {})[str(booth.id)] = _card(booth)

    points = {
        "type": "FeatureCollection",
        "features": [_point_feature(booth, cf_of[booth.id]) for booth in booths],
    }
    return points, cards


def _folder_order(name: str) -> tuple[datetime, int] | None:
    """
    Return a version folder's (publish time, version) from its name, or None
    if the name isn't a version folder's.

    Folders sort by this: times are whole seconds, so a small election can
    publish twice in one second, and the version breaks the tie (as a number,
    so v10 comes after v9).

    Example:
        >>> _folder_order("v143-20270116093012")
        (datetime.datetime(2027, 1, 16, 9, 30, 12, tzinfo=datetime.timezone.utc), 143)
    """
    match = VERSION_FOLDER_NAME.match(name)
    if not match:
        return None
    published = datetime.strptime(
        match.group(2), publish_keys.VERSION_FOLDER_TIMESTAMP_FORMAT
    ).replace(tzinfo=timezone.utc)
    return published, int(match.group(1))


def _version_folders(
    sink: Sink, election_folder: str
) -> list[tuple[tuple[datetime, int], str]]:
    """Return an election's version folders as ((time, version), name), oldest first."""
    folders = []
    for name in sink.list_folders(election_folder):
        order = _folder_order(name)
        if order:
            folders.append((order, name))
    return sorted(folders)


def _delete_unlisted_versions(
    sink: Sink, election_id: int, previous: tuple[datetime, int] | None
) -> None:
    """
    Delete an election's version folders newer than its listed version.

    Only a failed publish leaves one: it uploaded, but `elections.json` never
    named it. Left there, pruning would take it for a successor and cut the
    listed version's 24 hours short. This runs before the upload, while
    `previous` still names what `elections.json` lists, so a later failure
    can't make an unlisted folder look listed.

    The sink's `elections.json` decides what's listed when it has the
    election: a run may have written it and died before recording that in
    Postgres, and a staging refresh restores Postgres columns that don't match
    the bucket. `previous` is used only when it doesn't.

    Args:
        sink: where the files are.
        election_id: the election.
        previous: `(Elections.published_at, Elections.published_version)`
            before this publish, or None if `published_at` is unset. If
            neither it nor `elections.json` names a version, every folder goes.
    """
    # The sink's own elections.json says what's listed; Postgres is the
    # fallback when it doesn't list the election.
    listed = previous
    manifest = sink.get(publish_keys.ELECTIONS)
    for entry in json.loads(manifest) if manifest else []:
        if entry["id"] == election_id:
            listed = _folder_order(entry["version_folder"])

    election_folder = publish_keys.ELECTION_FOLDER.format(election_id=election_id)
    for order, name in _version_folders(sink, election_folder):
        if listed is None or order > listed:
            sink.delete_folder(f"{election_folder}{name}/")


def _prune_superseded_versions(
    sink: Sink, election_id: int, current: str, now: datetime
) -> None:
    """
    Delete an election's version folders superseded more than 24 hours ago
    (round 134).

    A folder is superseded when the next folder (by publish time) appeared.
    It's measured from that successor's timestamp, not the folder's own: a
    version that was current for days must survive another day after it's
    replaced, for the tabs still reading it. The current folder never goes.
    Unlisted folders are already gone (`_delete_unlisted_versions`).

    Args:
        sink: where the files are.
        election_id: the election whose folders to prune.
        current: the folder just published, for example "v143-20270116093012".
        now: the publish time.
    """
    election_folder = publish_keys.ELECTION_FOLDER.format(election_id=election_id)
    folders = _version_folders(sink, election_folder)
    for (_, name), ((successor_published, _), _) in zip(folders, folders[1:]):
        if name != current and now - successor_published > PRUNE_AFTER:
            sink.delete_folder(f"{election_folder}{name}/")


def _elections_json_entry(
    election: Elections, version: int, published_at: datetime, has_stats: bool
) -> dict:
    """
    Return an election's entry in `elections.json`: its public details and
    where its current version lives.

    `polling_day` is the plain polling date (A26); with `jurisdiction` it gives
    the site the time zone for the "open" rule. There's no submissions-open
    flag (round 129). `has_stats` says whether its version folder holds a
    stats file (A16).
    """
    parts = _folder_parts(election.id, version, published_at)
    return {
        "id": election.id,
        "name": election.name,
        "name_url_safe": get_url_safe_election_name(election.name),
        "short_name": election.short_name,
        "geom": json.loads(election.geom.geojson),
        "is_primary": election.is_primary,
        "is_federal": election.is_federal,
        "is_state": election.is_state,
        "polling_day": get_polling_date(election).isoformat(),
        "polling_places_loaded": election.polling_places_loaded,
        "jurisdiction": election.jurisdiction,
        "published_version": version,
        "published_at": published_at.astimezone(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        # The folder's name, for example v143-20270116093012 (round 158).
        "version_folder": "v{version}-{timestamp}".format(**parts),
        # Same-origin paths (round 51). A15 writes the points and card files,
        # A16 the stats file; elections without stats have none.
        "files": {
            "points": "/" + publish_keys.POINTS.format(**parts),
            "cards": "/" + publish_keys.CARDS_FOLDER.format(**parts),
            "stats": "/" + publish_keys.STATS.format(**parts) if has_stats else None,
        },
        # The compat route, which serves the election's map image (A24, doc 15 §4.5).
        "map_image_url": f"/api/0.1/map_image/{election.id}/",
    }


def _listed_stats(sink: Sink) -> dict[tuple[int, str], bool]:
    """
    Return whether each version listed in the sink's `elections.json` has a
    stats file, keyed by (election id, version folder name).

    Whether a folder holds `stats.json` is a fact about that folder: a stats
    failure (`_build_stats`) or a folder from before A16 has none. Rebuilding
    another election's entry from Postgres can't tell, so it's carried over
    from the entry that listed the same folder, or checked in the sink when
    no entry lists it.

    Example:
        >>> _listed_stats(sink)
        {(1, 'v143-20270116093012'): False, (2, 'v3-20270116093012'): True}
    """
    manifest = sink.get(publish_keys.ELECTIONS)
    return {
        (entry["id"], entry["version_folder"]): bool(
            entry.get("files", {}).get("stats")
        )
        for entry in (json.loads(manifest) if manifest else [])
    }


def _upcoming_entry(election: Elections) -> dict:
    """Return a hidden election's public details for the upcoming file."""
    return {
        "id": election.id,
        "name": election.name,
        "polling_day": get_polling_date(election).isoformat(),
        "jurisdiction": election.jurisdiction,
    }


def _build_stats(election: Elections) -> bytes | None:
    """
    Return an election's stats as the stats view renders them, or None if it
    has none or they can't be built.

    Stats are an extra (A16): an election whose vote counts break the
    Sausagelytics queries (the stats view returns a 500 for it today) still
    gets its points and card files. The error is logged, so it reaches Sentry.
    """
    try:
        # A savepoint: a failed stats query mustn't abort the publish's
        # transaction.
        with transaction.atomic():
            sausagelytics = get_sausagelytics(election)
            return _api_json_bytes(sausagelytics.get_stats()) if sausagelytics else None
    except Exception:
        logger.exception(f"Stats for election {election.id} failed; publishing without")
        return None


def _api_json_bytes(data) -> bytes:
    """
    Render `data` as today's `/api/0.1` views do (DRF's JSONRenderer: compact,
    UTF-8), so a compat copy is byte-identical to the view's response (A16).
    """
    return JSONRenderer().render(data)


def build_compat_copies(
    election: Elections, stats: bytes | None, today: date
) -> dict[str, bytes]:
    """
    Build the `/api/0.1` compatibility copies (A16, doc 15 §4.3): today's
    public responses, byte for byte, built with the views' own serializers.

    Documented differences from the views:
    - `map/` lists booths in id order (the view's order is whatever Postgres
      returns);
    - `elections/public/` leaves out test elections (doc 15 §4.1);
    - `elections/upcoming/` lists hidden, non-test elections from `today` on,
      with no 12-week limit: the copy only changes on a publish, so the window
      would go stale (doc 15 §4.3; the site applies it, rounds 129-130).

    Args:
        election: the election being published. A hidden or test election
            gets only the two election lists, which no longer show it.
        stats: its stats as the stats view renders them, or None if it has
            none (or isn't public).
        today: the publish date in Perth, the lower bound for upcoming.

    Returns:
        A dict of storage key to file body.
    """
    copies = {}

    if not (election.is_hidden or election.is_test):
        booths = (
            get_active_polling_place_queryset()
            .filter(election_id=election.id)
            .order_by("id")
        )
        copies[publish_keys.COMPAT_MAP.format(election_id=election.id)] = (
            _api_json_bytes(PollingPlacesGeoJSONSerializer(booths, many=True).data)
        )

        if stats is not None:
            copies[publish_keys.COMPAT_STATS.format(election_id=election.id)] = stats

    public = Elections.objects.filter(is_hidden=False, is_test=False).order_by(
        "-election_day"
    )
    copies[publish_keys.COMPAT_ELECTIONS_PUBLIC] = _api_json_bytes(
        ElectionsSerializer(public, many=True).data
    )

    hidden = Elections.objects.filter(is_hidden=True, is_test=False).order_by(
        "-election_day"
    )
    upcoming = [e for e in hidden if get_polling_date(e) >= today]
    copies[publish_keys.COMPAT_ELECTIONS_UPCOMING] = _api_json_bytes(
        ElectionsSerializer(upcoming, many=True).data
    )

    return copies


def publish_election(  # noqa: C901 (one ordered run: query, build, upload, flip, prune)
    election_id: int,
    force: bool = False,
    sink: Sink | None = None,
    now: datetime | None = None,
) -> dict | None:
    """
    Publish an election's files and rewrite `elections.json` (A14, doc 15 §5.2).

    For a public election this writes a new version folder holding the points
    file, card files (A15) and stats (A16), and the map image's fallback card
    until the first render and the current copy for the primary election
    (A24); lists the folder in `elections.json`, queues the map screenshot,
    writes the `/api/0.1` compat copies (A16), then prunes superseded
    folders. For a hidden or test election it deletes the election's files
    and drops it from `elections.json` (round 161). Either way the upcoming
    file and the election list compat copies are rewritten.

    Only one publisher may run at a time: `elections.json` is rebuilt from
    Postgres each time, so a second writer with an older read could roll it
    back. There's one worker on the publish queue, and the runbook stops it
    while the backfill (A17) calls this directly.

    The compat copies are built and written after the `elections.json` flip,
    from a fresh read: on a federal election they take a few seconds, which
    would otherwise delay the site's files (doc 15 §5.2).

    Version rule: `data_version` is read first, then every query runs in one
    REPEATABLE READ transaction, and that number names the folder and becomes
    `published_version`. A change committed while this runs has a higher
    version, so the waiting job publishes it. Must not be called inside a
    transaction (the isolation level has to be set first).

    Args:
        election_id: the election to publish.
        force: publish even when `published_version >= data_version` and the
            last run didn't fail.
        sink: where to write; defaults to the `PUBLISH_SINK` setting.
        now: the publish time, for tests; defaults to now.

    Returns:
        The run's log record, or None if the election was already up to date.
    """
    timings = {}
    started = stage_started = time.monotonic()

    def end_stage(name: str) -> None:
        nonlocal stage_started
        timings[name] = round(time.monotonic() - stage_started, 3)
        stage_started = time.monotonic()

    version_read_at = timezone.now()
    versions = Elections.objects.values(
        "data_version", "published_version", "last_publish_error"
    ).get(id=election_id)
    version = versions["data_version"]
    # A run that failed or was killed after recording its version (writing the
    # compat copies or pruning) left an error; its retry must run again, not skip.
    if (
        not force
        and versions["published_version"] >= version
        and not versions["last_publish_error"]
    ):
        logger.info(
            json.dumps(
                {
                    "event": "publish_skipped",
                    "election_id": election_id,
                    "version": version,
                }
            )
        )
        return None

    files_written = 0
    bytes_written = 0

    def put(
        key: str,
        body: bytes,
        cache_control: str,
        content_encoding: str | None = None,
    ) -> None:
        nonlocal files_written, bytes_written
        sink.put(key, body, JSON_CONTENT_TYPE, cache_control, content_encoding)
        files_written += 1
        bytes_written += len(body)

    try:
        # Inside the try, so a sink that can't start (e.g. no S3 credentials)
        # is recorded in last_publish_error too.
        sink = sink or get_sink()

        # Query: one consistent snapshot of everything the files are built from.
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            election = Elections.objects.get(id=election_id)
            is_public = not (election.is_hidden or election.is_test)
            booths = _published_booths(election_id) if is_public else []
            # Stats take about 0.1 s on a federal election, so they're built
            # here, in the same snapshot as the booths (A16).
            stats = _build_stats(election) if is_public else None
            listed = list(
                Elections.objects.filter(is_hidden=False, is_test=False)
                .exclude(id=election_id)
                .exclude(published_at=None)
                .order_by("id")
            )
            hidden = list(
                Elections.objects.filter(is_hidden=True, is_test=False).order_by("id")
            )
        end_stage("query")

        # Build. Version folders count whole seconds, so published_at does too.
        published_at = (now or timezone.now()).replace(microsecond=0)
        parts = _folder_parts(election_id, version, published_at)
        version_files = {}
        if is_public:
            points, cards = build_points_and_cards(booths)
            uncompressed = {publish_keys.POINTS.format(**parts): points}
            for cf, file_cards in cards.items():
                uncompressed[publish_keys.CARDS.format(**parts, cf=cf)] = file_cards

            # Brotli-11 is most of the build time and releases the GIL, so the
            # files are compressed in parallel. map() keeps the order, so the
            # files and the upload order are the same as compressing one by one.
            with ThreadPoolExecutor(max_workers=COMPRESS_WORKERS) as pool:
                version_files = dict(
                    zip(
                        uncompressed,
                        pool.map(_brotli_json_bytes, uncompressed.values()),
                    )
                )
            if stats is not None:
                version_files[publish_keys.STATS.format(**parts)] = brotli.compress(
                    stats, quality=11
                )

        listed_stats = _listed_stats(sink)
        entries = []
        for e in listed:
            e_parts = _folder_parts(e.id, e.published_version, e.published_at)
            folder = "v{version}-{timestamp}".format(**e_parts)
            # A folder the manifest doesn't list (after a staging refresh, or a
            # crash before Postgres recorded the flip): look for its file.
            has_stats = listed_stats.get((e.id, folder))
            if has_stats is None:
                has_stats = sink.get(publish_keys.STATS.format(**e_parts)) is not None
            entries.append(
                _elections_json_entry(
                    e, e.published_version, e.published_at, has_stats=has_stats
                )
            )
        if is_public:
            entries.append(
                _elections_json_entry(
                    election, version, published_at, has_stats=stats is not None
                )
            )
        entries.sort(key=lambda entry: entry["id"])

        today = published_at.astimezone(PERTH).date()
        upcoming = [_upcoming_entry(e) for e in hidden if get_polling_date(e) >= today]
        end_stage("build")

        # Upload: the version folder, before elections.json names it. First
        # clear any folder a failed publish left (see the helper).
        if is_public:
            previous = (
                (election.published_at, election.published_version)
                if election.published_at
                else None
            )
            _delete_unlisted_versions(sink, election_id, previous)
        for key, body in version_files.items():
            put(key, body, CACHE_IMMUTABLE, content_encoding="br")

        # Map images (A24): the fallback card until the first render, so the
        # map_image_url elections.json lists always has an image, and the
        # current copy when this is the primary election, so it follows a
        # change of primary even if the next render fails.
        if is_public:
            for body in ensure_map_images(election, sink):
                files_written += 1
                bytes_written += len(body)
        end_stage("upload")

        # Flip: elections.json last, in one PUT, so a partial version is never
        # listed (round 128).
        put(publish_keys.UPCOMING, _to_json_bytes(upcoming), CACHE_SHORT)
        put(publish_keys.ELECTIONS, _to_json_bytes(entries), CACHE_SHORT)
        end_stage("flip")

        # Record a public publish as soon as it's listed: the next
        # elections.json is built from these columns, so a pruning failure
        # mustn't leave them behind the file (that would roll it back). A
        # hidden election is recorded after its files go, so a failed delete
        # is retried rather than skipped as up to date.
        # .update(), not .save(): a save would fire the Elections post_save
        # signal and queue another publish.
        recorded = {
            "published_version": version,
            # Changes made during this run are still waiting: the oldest of
            # them can't be older than this run's read of the version.
            "data_changed_at": Case(
                When(data_version__gt=version, then=version_read_at),
                default=F("data_changed_at"),
            ),
            "last_publish_error": "",
        }
        if is_public:
            Elections.objects.filter(id=election_id).update(
                published_at=published_at,
                **{**recorded, "last_publish_error": PUBLISH_UNFINISHED},
            )

            # Doc 15 §5.2: the screenshot runs in its own job after the flip,
            # so a publish never waits on Selenium. Queued before pruning: a
            # retry after a pruning failure is skipped as up to date.
            task_generate_election_map_screenshot.delay(election_id=election_id)

        # Compat: the /api/0.1 copies, stored uncompressed (round 125).
        for key, body in build_compat_copies(election, stats, today).items():
            put(key, body, CACHE_SHORT)
        if is_public and stats is None:
            # Don't leave an earlier version's stats up after a stats failure.
            sink.delete(publish_keys.COMPAT_STATS.format(election_id=election_id))
        end_stage("compat")

        # Prune: superseded versions of a public election (round 134); all of a
        # hidden or test election's files (round 161).
        if is_public:
            _prune_superseded_versions(
                sink,
                election_id,
                "v{version}-{timestamp}".format(**parts),
                published_at,
            )
        else:
            folder = publish_keys.ELECTION_FOLDER.format(election_id=election_id)
            sink.delete_folder(folder)
            for template in publish_keys.ELECTION_COMPAT_KEYS:
                sink.delete(template.format(election_id=election_id))
            # The current copy is this election's image while it's primary.
            if election.is_primary:
                sink.delete(publish_keys.CURRENT_MAP_IMAGE)
        end_stage("prune")

        if is_public:
            Elections.objects.filter(id=election_id).update(last_publish_error="")
        else:
            Elections.objects.filter(id=election_id).update(
                published_at=None, **recorded
            )
    except Exception as err:
        error = f"{type(err).__name__}: {err}"
        Elections.objects.filter(id=election_id).update(last_publish_error=error)
        # Failed runs get their log line too, with the stages that finished.
        logger.error(
            json.dumps(
                {
                    "event": "publish_failed",
                    "election_id": election_id,
                    "version": version,
                    "error": error,
                    "timings": timings,
                    "total": round(time.monotonic() - started, 3),
                }
            )
        )
        raise

    record = {
        "event": "publish",
        "election_id": election_id,
        "version": version,
        "public": is_public,
        "booths": len(booths),
        "files_written": files_written,
        "bytes": bytes_written,
        "timings": timings,
        "total": round(time.monotonic() - started, 3),
    }
    logger.info(json.dumps(record))
    return record


def ensure_map_images(election: Elections, sink: Sink) -> list[bytes]:
    """
    Make sure a public election's map image URL serves an image (A24, A17).

    Writes the branded fallback card if the sink has no image for the election
    yet, and, if the election is the primary one, copies its image to
    `api/0.1/current_map_image.png`, so the current copy follows a change of
    primary even if the next render fails. A rendered image is kept.

    Args:
        election: the election, as read for this publish.
        sink: where to write.

    Returns:
        The bodies written, for the publish's file and byte counts.
    """
    written = []
    image_key = publish_keys.MAP_IMAGE.format(election_id=election.id)
    image = sink.get(image_key)
    if image is None:
        image = draw_fallback_card(election.name)
        sink.put(image_key, image, PNG_CONTENT_TYPE, CACHE_SHORT)
        written.append(image)
        # The key now holds the card, not a render (hiding deleted it, or a
        # staging refresh copied the column), so it reads as still needing one.
        # .update(), not .save(): a save would queue another publish.
        Elections.objects.filter(id=election.id).update(map_image_key="")
    if election.is_primary:
        sink.put(publish_keys.CURRENT_MAP_IMAGE, image, PNG_CONTENT_TYPE, CACHE_SHORT)
        written.append(image)
    return written


def draw_fallback_card(election_name: str) -> bytes:
    """
    Draw an election's branded fallback card: the site's logo above the
    election's name, 1200x630, as PNG (doc 15 §4.5, round 65).

    It stands in for the map image until the first render succeeds. A17's
    backfill uses it for elections without an image.

    Args:
        election_name: the name to write under the logo.

    Returns:
        The card as PNG bytes.
    """
    width, height = FALLBACK_CARD_SIZE
    card = Image.new("RGB", FALLBACK_CARD_SIZE, "white")

    with Image.open(LOGO_PATH) as logo_file:
        logo = logo_file.convert("RGBA")
    logo.thumbnail((340, 340))
    card.paste(logo, ((width - logo.width) // 2, 60), logo)

    # Shrink the text until a long name fits, with a 60px margin each side.
    draw = ImageDraw.Draw(card)
    size = 64
    font = ImageFont.load_default(size=size)
    while size > 24 and draw.textlength(election_name, font=font) > width - 120:
        size -= 4
        font = ImageFont.load_default(size=size)
    draw.text(
        (width // 2, 510),
        election_name,
        fill=FALLBACK_CARD_TEXT_COLOUR,
        font=font,
        anchor="mm",
    )

    out = io.BytesIO()
    card.save(out, format="PNG")
    return out.getvalue()


def publish_map_screenshot(election_id: int, sink: Sink | None = None) -> None:
    """
    Render an election's map image and write it through the sink (A24).

    The image goes to `api/0.1/map_image/{id}.png`, and to the current copy
    too when the election is the primary one; then `map_image_key` is set and
    `map_image_failures` reset. If the render fails, the last good image stays,
    `map_image_failures` goes up, the third failure in a row posts one Discord
    message (round 65), and the error is re-raised for Sentry.

    Hidden and test elections are skipped: their files are deleted when they're
    hidden (round 161), and a render would write the image back. An election
    hidden during the render has what this wrote deleted again.

    Args:
        election_id: the election to render.
        sink: where to write; defaults to the `PUBLISH_SINK` setting.
    """
    election = Elections.objects.get(id=election_id)
    if election.is_hidden or election.is_test:
        return

    sink = sink or get_sink()
    try:
        image = get_map_screenshot(election)
    except Exception:
        # .update(), not .save(): a save would queue another publish.
        Elections.objects.filter(id=election_id).update(
            map_image_failures=F("map_image_failures") + 1
        )
        failures = Elections.objects.values_list("map_image_failures", flat=True).get(
            id=election_id
        )
        if failures == MAP_IMAGE_ALARM_FAILURES:
            send_discord_webhook_message(
                f"The map image for {election.name} has failed to render "
                f"{failures} times in a row. It keeps its last good image; "
                "the errors are in Sentry."
            )
        raise

    key = publish_keys.MAP_IMAGE.format(election_id=election_id)
    wrote_current = False
    try:
        sink.put(key, image, PNG_CONTENT_TYPE, CACHE_SHORT)
        # Re-read: the primary may have changed during the render, and the old
        # primary's image mustn't overwrite the new primary's current copy.
        wrote_current = Elections.objects.filter(
            id=election_id, is_primary=True
        ).exists()
        if wrote_current:
            sink.put(
                publish_keys.CURRENT_MAP_IMAGE, image, PNG_CONTENT_TYPE, CACHE_SHORT
            )
    finally:
        # A13: this job runs on its own worker, so the election may have been
        # hidden during the render and its files deleted already. Check after
        # writing, even a failed one, and undo: if it's hidden after this
        # check, that publish runs later and deletes these files itself. Like
        # the hide, the current copy goes only while it's still primary:
        # otherwise it's the new primary's.
        election.refresh_from_db(fields=["is_hidden", "is_test", "is_primary"])
        hidden = election.is_hidden or election.is_test
        if hidden:
            sink.delete(key)
            if wrote_current and election.is_primary:
                sink.delete(publish_keys.CURRENT_MAP_IMAGE)
    if hidden:
        return

    Elections.objects.filter(id=election_id).update(
        map_image_key=key, map_image_failures=0
    )
