"""
Polling day for run-out and red-cross tip-offs and the pending unofficial-stalls
list: the date where the booth is, from its own state (maintainer, 2026-12-05).
"""

from datetime import datetime
from unittest.mock import patch

import pytest

from demsausage.app.enums import PollingPlaceJurisdiction
from demsausage.app.models import Elections, Stalls
from demsausage.app.sausage.elections import PERTH, is_it_election_day
from demsausage.app.views.stall_unofficial_views import (
    get_pending_unofficial_stalls_queryset,
)


def _utc(value: str) -> datetime:
    return datetime.fromisoformat(value + "+00:00")


def _election(jurisdiction: str) -> Elections:
    """An unsaved election on Saturday 27 March 2027, saved as midnight Perth like admin does."""
    return Elections(
        election_day=datetime(2027, 3, 27, tzinfo=PERTH), jurisdiction=jurisdiction
    )


@pytest.mark.parametrize(
    "now, expected",
    [
        ("2027-03-26T13:30", True),  # 00:30 AEDT on polling day (26th in Perth)
        ("2027-03-27T12:30", True),  # 23:30 AEDT on polling day
        ("2027-03-26T12:30", False),  # 23:30 AEDT the day before
        ("2027-03-27T13:30", False),  # 00:30 AEDT the day after
    ],
)
def test_nsw_booth_uses_sydney_time(now, expected):
    election = _election(PollingPlaceJurisdiction.NSW)

    assert is_it_election_day(election, "NSW", _utc(now)) is expected


@pytest.mark.parametrize(
    "now, expected",
    [
        ("2027-03-26T16:30", True),  # 00:30 AWST on polling day
        ("2027-03-27T15:30", True),  # 23:30 AWST on polling day
        ("2027-03-27T16:30", False),  # 00:30 AWST the day after
    ],
)
def test_wa_booth_uses_perth_time(now, expected):
    election = _election(PollingPlaceJurisdiction.WA)

    assert is_it_election_day(election, "WA", _utc(now)) is expected


def test_federal_election_runs_per_booth():
    """01:00 AEDT on the 28th is still 22:00 on polling day in Perth."""
    election = _election(PollingPlaceJurisdiction.AUS)
    now = _utc("2027-03-27T14:00")

    assert is_it_election_day(election, "NSW", now) is False
    assert is_it_election_day(election, "WA", now) is True


@pytest.mark.parametrize("state", ["Overseas", "Bondi", None])
def test_unknown_states_use_django_time_zone(state):
    election = _election(PollingPlaceJurisdiction.AUS)

    assert is_it_election_day(election, state, _utc("2027-03-27T15:30")) is True
    assert is_it_election_day(election, state, _utc("2027-03-27T16:30")) is False


@pytest.mark.django_db
def test_pending_unofficial_list_uses_each_stalls_state(test_election):
    test_election.election_day = datetime(2027, 3, 27, tzinfo=PERTH)
    test_election.save()

    def stall(state):
        return Stalls.objects.create(
            election=test_election,
            name="Synthetic stall",
            description="Test",
            noms={"bbq": True},
            email="test@example.com",
            submitter_type="owner",
            location_info={
                "name": "Test Hall",
                "address": "1 Test St",
                "state": state,
                "geom": {"type": "Point", "coordinates": [144.9631, -37.8136]},
            },
        )

    with patch("demsausage.app.signals.send_discord_webhook_message"):
        stall("NSW")
        wa, overseas = stall("WA"), stall("Overseas")

    # 01:00 AEDT on the 28th: polling day is over in Sydney, not in Perth.
    with patch("django.utils.timezone.now", return_value=_utc("2027-03-27T14:00")):
        listed = set(get_pending_unofficial_stalls_queryset())

    assert listed == {wa, overseas}
