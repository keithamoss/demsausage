import json
from datetime import datetime

from django.core.management.base import BaseCommand
from django.utils import timezone

from demsausage.app.models import Elections


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def get_publish_status(now: datetime | None = None) -> list[dict]:
    """
    Return each non-hidden election's publish state, ordered by id (A14, doc 15 §8).

    `lag_seconds` is how long the oldest unpublished change has waited: now
    minus `data_changed_at`, when `data_version` is ahead of
    `published_version`; otherwise None.

    Example:
        [{"id": 1, "name": "...", "data_version": 4, "published_version": 3,
          "data_changed_at": "...", "published_at": "...", "lag_seconds": 12,
          "last_publish_error": ""}]
    """
    now = now or timezone.now()
    status = []
    for election in Elections.objects.filter(is_hidden=False).order_by("id"):
        behind = election.data_version > election.published_version
        lag = (
            int((now - election.data_changed_at).total_seconds())
            if behind and election.data_changed_at is not None
            else None
        )
        status.append(
            {
                "id": election.id,
                "name": election.name,
                "data_version": election.data_version,
                "published_version": election.published_version,
                "data_changed_at": _iso(election.data_changed_at),
                "published_at": _iso(election.published_at),
                "lag_seconds": lag,
                "last_publish_error": election.last_publish_error,
            }
        )
    return status


class Command(BaseCommand):
    help = (
        "Print each non-hidden election's data and published versions, last "
        "publish, publish lag and last error (the publish-lag runbook command)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", help="Output JSON.")

    def handle(self, *args, **options):
        status = get_publish_status()

        if options["json"]:
            self.stdout.write(json.dumps(status))
            return

        for row in status:
            line = (
                f"{row['id']} {row['name']}: data v{row['data_version']}, "
                f"published v{row['published_version']} at {row['published_at']}, "
                f"changed at {row['data_changed_at']}"
            )
            if row["lag_seconds"] is not None:
                line += f", lag {row['lag_seconds']}s"
            if row["last_publish_error"]:
                line += f", error: {row['last_publish_error']}"
            self.stdout.write(line)
