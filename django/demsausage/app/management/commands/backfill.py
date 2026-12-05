import json
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from demsausage.app.sausage.publishing import (
    elections_in_publish_order,
    ensure_map_images,
    get_sink,
    publish_election,
)


class Command(BaseCommand):
    help = (
        "Publish every public election once, synchronously, through the sink "
        "named on the command line, current elections first (A17). Elections "
        "already up to date are skipped unless --force is given."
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
        parser.add_argument(
            "--force",
            action="store_true",
            help="Publish even when published_version >= data_version.",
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
