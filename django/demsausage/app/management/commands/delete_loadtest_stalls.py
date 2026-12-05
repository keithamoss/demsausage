"""
Delete the stalls a load test submitted to a test election (D10).

The Locust write scenarios (`infra/loadtest/`) give every stall an email
starting with `loadtest-`. This deletes those stalls, and their history rows
(which hold the load-test machine's IP), from one `is_test` election. Other
stalls in the election, such as the synthetic fixture's, are kept.

Usage:
    python manage.py delete_loadtest_stalls --election-id 123
    python manage.py delete_loadtest_stalls --election-id 123 --json
"""

import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from demsausage.app.models import Elections, Stalls

# Shared with infra/loadtest/common.py, which builds the emails.
LOADTEST_EMAIL_PREFIX = "loadtest-"


def delete_loadtest_stalls(election: Elections) -> dict:
    """Delete the load test's stalls, and their history, from a test election.

    Args:
        election: the election the load test wrote to. It must be `is_test`.

    Returns:
        The counts deleted, e.g. `{"election_id": 123, "stalls": 12000,
        "history_rows": 24000}`.

    Raises:
        CommandError: if the election isn't a test election.
    """
    if election.is_test is False:
        raise CommandError(f"Election {election.id} is not a test election")

    with transaction.atomic():
        stalls = Stalls.objects.filter(
            election=election, email__startswith=LOADTEST_EMAIL_PREFIX
        )
        stall_ids = list(stalls.values_list("id", flat=True))
        stalls.delete()

        # Deleting adds a history row per stall, so remove the history after.
        history_rows, _ = Stalls.history.filter(id__in=stall_ids).delete()

    return {
        "election_id": election.id,
        "stalls": len(stall_ids),
        "history_rows": history_rows,
    }


class Command(BaseCommand):
    help = "Delete the stalls a load test submitted to a test election (D10)."

    def add_arguments(self, parser):
        parser.add_argument("--election-id", type=int, required=True)
        parser.add_argument("--json", action="store_true", help="Print JSON")

    def handle(self, *args, **options):
        try:
            election = Elections.objects.get(id=options["election_id"])
        except Elections.DoesNotExist as err:
            raise CommandError(f"No election {options['election_id']}") from err

        result = delete_loadtest_stalls(election)

        if options["json"]:
            self.stdout.write(json.dumps(result))
        else:
            self.stdout.write(
                f"Deleted {result['stalls']} load-test stalls and "
                f"{result['history_rows']} history rows from election "
                f"{result['election_id']}."
            )
