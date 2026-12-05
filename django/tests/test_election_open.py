import json
import os
from datetime import date, datetime
from unittest.mock import patch

import pytest
from rest_framework.test import APIRequestFactory

from demsausage.app.enums import PollingPlaceJurisdiction
from demsausage.app.models import Elections, Stalls
from demsausage.app.sausage.elections import PERTH, is_election_open
from demsausage.app.sausage.mailgun import make_confirmation_hash
from demsausage.app.views.stall_views import StallsViewSet

VECTORS_PATH = os.path.join(
    os.path.dirname(__file__),
    "..",
    "..",
    "shared",
    "test-vectors",
    "election_open.json",
)

with open(VECTORS_PATH) as f:
    VECTORS = json.load(f)

# A VIC election on Saturday 27 March 2027: polling day ends at 13:00 UTC (midnight AEDT).
MINUTE_BEFORE_MIDNIGHT = datetime.fromisoformat("2027-03-27T12:59:00+00:00")
MINUTE_AFTER_MIDNIGHT = datetime.fromisoformat("2027-03-27T13:01:00+00:00")


def _election_on(polling_day: str, jurisdiction: str) -> Elections:
    """An unsaved election whose election_day is midnight Perth, as admin saves it."""
    day = date.fromisoformat(polling_day)
    return Elections(
        election_day=datetime(day.year, day.month, day.day, tzinfo=PERTH),
        jurisdiction=jurisdiction,
    )


@pytest.mark.parametrize("case", VECTORS)
def test_shared_election_open_vectors(case):
    election = _election_on(case["polling_day"], case["jurisdiction"])
    now = datetime.fromisoformat(case["now"].replace("Z", "+00:00"))

    assert is_election_open(election, case["state"], now) is case["open"]


@pytest.fixture
def vic_election(test_election):
    test_election.jurisdiction = PollingPlaceJurisdiction.VIC
    test_election.is_hidden = False
    test_election.election_day = datetime(2027, 3, 27, tzinfo=PERTH)
    test_election.save()
    return test_election


def _submit_stall(election, now):
    request = APIRequestFactory().post(
        "/api/0.1/stalls/",
        {
            "election": election.id,
            "submitter_type": "owner",
            "name": "Test stall",
            "description": "Test",
            "noms": {"bbq": True},
            "email": "test@example.com",
            "location_info": {
                "name": "Test Hall",
                "address": "1 Test St",
                "state": "VIC",
                "geom": {"type": "Point", "coordinates": [144.9631, -37.8136]},
            },
        },
        format="json",
    )
    with (
        patch("demsausage.app.sausage.elections.timezone.now", return_value=now),
        patch("demsausage.app.signals.send_discord_webhook_message"),
        patch("demsausage.app.views.stall_views.send_stall_submitted_email"),
    ):
        return StallsViewSet.as_view({"post": "create"})(request)


@pytest.mark.django_db
def test_submission_accepted_one_minute_before_midnight(vic_election):
    response = _submit_stall(vic_election, MINUTE_BEFORE_MIDNIGHT)

    assert response.status_code == 201
    assert Stalls.objects.filter(election=vic_election).count() == 1


@pytest.mark.django_db
def test_submission_rejected_one_minute_after_midnight(vic_election):
    response = _submit_stall(vic_election, MINUTE_AFTER_MIDNIGHT)

    assert response.status_code == 400
    assert response.data["detail"] == "This election is no longer active"
    assert Stalls.objects.filter(election=vic_election).count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    "now, status_code",
    [
        # 11:00 AEDT on polling day, when the UTC date is the day before (was a 418).
        (datetime.fromisoformat("2027-03-27T00:00:00+00:00"), 200),
        (MINUTE_AFTER_MIDNIGHT, 418),
    ],
)
def test_edit_link_open_until_midnight(vic_election, now, status_code):
    with patch("demsausage.app.signals.send_discord_webhook_message"):
        stall = Stalls.objects.create(
            election=vic_election,
            name="Test stall",
            description="Test",
            noms={"bbq": True},
            email="test@example.com",
            submitter_type="owner",
            location_info={
                "name": "Test Hall",
                "address": "1 Test St",
                "state": "VIC",
                "geom": {"type": "Point", "coordinates": [144.9631, -37.8136]},
            },
        )
    token = "test-token"
    request = APIRequestFactory().get(
        f"/api/0.1/stalls/{stall.id}/",
        {"token": token, "signature": make_confirmation_hash(stall.id, token)},
    )

    with patch("demsausage.app.sausage.elections.timezone.now", return_value=now):
        response = StallsViewSet.as_view({"get": "retrieve"})(request, pk=stall.id)

    assert response.status_code == status_code
