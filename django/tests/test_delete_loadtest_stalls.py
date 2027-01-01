"""The load-test clean-up deletes only the load test's stalls, from test elections (D10)."""

import json
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from demsausage.app.models import Stalls

LOCATION_INFO = {
    "name": "Test Hall",
    "address": "1 Test St, Testville NSW 2000",
    "state": "NSW",
    "geom": {"type": "Point", "coordinates": [151.2093, -33.8688]},
}


def _stall(election, email: str) -> Stalls:
    """A pending tip-off with the given email."""
    with patch("demsausage.app.signals.send_discord_webhook_message"):
        return Stalls.objects.create(
            election=election,
            name="",
            description="",
            noms={"bbq": True},
            email=email,
            submitter_type="tipoff",
            location_info=LOCATION_INFO,
        )


@pytest.mark.django_db
def test_deletes_only_loadtest_stalls_and_their_history(test_election):
    loadtest = _stall(test_election, "loadtest-1@example.com")
    kept = _stall(test_election, "jess.1@example.com")

    out = StringIO()
    call_command(
        "delete_loadtest_stalls",
        "--election-id",
        str(test_election.id),
        "--json",
        stdout=out,
    )

    assert json.loads(out.getvalue()) == {
        "election_id": test_election.id,
        "stalls": 1,
        "history_rows": 2,  # the create and the delete
    }
    assert list(Stalls.objects.values_list("id", flat=True)) == [kept.id]
    assert not Stalls.history.filter(id=loadtest.id).exists()
    assert Stalls.history.filter(id=kept.id).exists()


@pytest.mark.django_db
def test_refuses_an_election_that_is_not_a_test(test_election):
    test_election.is_test = False
    test_election.save()
    _stall(test_election, "loadtest-1@example.com")

    with pytest.raises(CommandError):
        call_command("delete_loadtest_stalls", "--election-id", str(test_election.id))

    assert Stalls.objects.count() == 1
