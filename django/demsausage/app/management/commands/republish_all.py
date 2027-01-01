import json

from django.core.management.base import BaseCommand

from demsausage.app.models import Elections
from demsausage.rq.jobs import (
    task_force_publish_election,
    task_regenerate_cached_election_data,
)


class Command(BaseCommand):
    help = (
        "Queue a publish of every election, current elections first (A14). "
        "Elections already up to date are skipped unless --force is given."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Publish even when published_version >= data_version.",
        )
        parser.add_argument("--json", action="store_true", help="Output JSON.")

    def handle(self, *args, **options):
        """
        Queue one publish job per election: the primary first, then by polling
        day, newest first. A job already waiting for an election absorbs the
        new one (the queue's deduplication); a forced job has its own name, so
        only another forced job absorbs it.
        """
        election_ids = list(
            Elections.objects.order_by("-is_primary", "-election_day").values_list(
                "id", flat=True
            )
        )
        for election_id in election_ids:
            if options["force"]:
                task_force_publish_election.delay(election_id=election_id)
            else:
                task_regenerate_cached_election_data.delay(election_id=election_id)

        if options["json"]:
            self.stdout.write(
                json.dumps({"queued": election_ids, "force": options["force"]})
            )
        else:
            self.stdout.write(
                f"Queued {len(election_ids)} elections: "
                + ", ".join(str(i) for i in election_ids)
            )
