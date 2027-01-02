import json
import os
from datetime import date, datetime
from unittest.mock import patch

import pytest
from django.contrib.gis.geos import Point
from rest_framework.test import APIClient, APIRequestFactory

from demsausage.app.enums import (
    PollingPlaceJurisdiction,
    PollingPlaceStatus,
    StallSubmitterType,
)
from demsausage.app.models import Elections, PollingPlaces, Stalls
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


# The tests below go through the real web address, so they catch a view that
# stops applying the rule, not just a mistake in the rule itself.


@pytest.fixture(autouse=True)
def rebuild_job():
    """Stop saved booths and stalls from queueing a real cache rebuild."""
    with patch("demsausage.rq.jobs.task_regenerate_cached_election_data.delay") as job:
        yield job


@pytest.fixture
def federal_election(test_election):
    """A visible federal election on Saturday 27 March 2027."""
    test_election.is_hidden = False
    test_election.election_day = datetime(2027, 3, 27, tzinfo=PERTH)
    test_election.save()
    return test_election


def _location(state: str) -> dict:
    """An unofficial stall's location in `state`."""
    return {
        "name": "Test Hall",
        "address": "1 Test St",
        "state": state,
        "geom": {"type": "Point", "coordinates": [144.9631, -37.8136]},
    }


def _call(method: str, url: str, payload: dict, now: datetime):
    """Send a public API request at `now`, without sending email or Discord messages."""
    client = APIClient(HTTP_X_FORWARDED_FOR="192.0.2.1")
    with (
        patch("demsausage.app.sausage.elections.timezone.now", return_value=now),
        patch("demsausage.app.signals.send_discord_webhook_message"),
        patch("demsausage.app.views.stall_views.send_stall_submitted_email"),
        patch("demsausage.app.views.stall_views.send_stall_edited_email"),
    ):
        return getattr(client, method)(url, payload, format="json", secure=True)


def _post_stall(election, now, submitter_type=StallSubmitterType.OWNER, **fields):
    """Submit a stall as the public forms do; `fields` adds to or replaces the payload."""
    payload = {
        "election": election.id,
        "submitter_type": submitter_type,
        "noms": {"bbq": True},
        "email": "test@example.com",
    }
    if submitter_type == StallSubmitterType.OWNER:
        payload |= {"name": "Test stall", "description": "Test"}
    else:
        payload |= {"tipoff_source": "other", "tipoff_source_other": "Walked past"}

    return _call("post", "/api/0.1/stalls/", payload | fields, now)


@pytest.mark.django_db
def test_submission_to_a_hidden_election_is_rejected(vic_election):
    vic_election.is_hidden = True
    vic_election.save()

    response = _post_stall(
        vic_election, MINUTE_BEFORE_MIDNIGHT, location_info=_location("VIC")
    )

    assert response.status_code == 400
    assert Stalls.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize("at_a_booth", [False, True])
@pytest.mark.parametrize("state, status_code", [("NSW", 400), ("WA", 201)])
def test_federal_submission_closes_in_the_stalls_own_state(
    federal_election, state, status_code, at_a_booth
):
    """01:00 AEDT on the 28th is still 22:00 on polling day in Perth."""
    if at_a_booth:
        federal_election.polling_places_loaded = True
        federal_election.save()
        booth = PollingPlaces.objects.create(
            election=federal_election,
            name="Test Hall",
            address="1 Test St",
            state=state,
            wheelchair_access="Full",
            geom=Point(144.9631, -37.8136, srid=4326),
            status=PollingPlaceStatus.ACTIVE,
        )
        where = {"polling_place": booth.id}
    else:
        where = {"location_info": _location(state)}

    now = datetime.fromisoformat("2027-03-27T14:00:00+00:00")
    response = _post_stall(federal_election, now, **where)

    assert response.status_code == status_code, response.content
    assert Stalls.objects.count() == (1 if status_code == 201 else 0)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "submitter_type, noms",
    [
        (StallSubmitterType.TIPOFF_RUN_OUT, {"bbq": True}),
        (StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME, {"nothing": True}),
    ],
)
@pytest.mark.parametrize(
    "now, status_code",
    [
        ("2027-03-26T12:59:00+00:00", 400),  # 23:59 AEDT the day before
        ("2027-03-26T13:01:00+00:00", 201),  # 00:01 AEDT on polling day
    ],
)
def test_polling_day_tip_offs_are_only_accepted_on_polling_day(
    vic_election, submitter_type, noms, now, status_code
):
    response = _post_stall(
        vic_election,
        datetime.fromisoformat(now),
        submitter_type,
        noms=noms,
        location_info=_location("VIC"),
    )

    assert response.status_code == status_code, response.content
    assert Stalls.objects.count() == (1 if status_code == 201 else 0)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "state, status_code, description",
    [("NSW", 418, "Before"), ("WA", 200, "After")],
)
def test_federal_edit_is_only_saved_while_open_in_the_stalls_own_state(
    federal_election, state, status_code, description
):
    """01:00 AEDT on the 28th is still 22:00 on polling day in Perth."""
    with patch("demsausage.app.signals.send_discord_webhook_message"):
        stall = Stalls.objects.create(
            election=federal_election,
            name="Test stall",
            description="Before",
            noms={"bbq": True},
            email="test@example.com",
            submitter_type=StallSubmitterType.OWNER,
            location_info=_location(state),
        )
    token = "test-token"

    response = _call(
        "patch",
        f"/api/0.1/stalls/{stall.id}/update_and_resubmit/",
        {
            "token": token,
            "signature": make_confirmation_hash(stall.id, token),
            "description": "After",
        },
        datetime.fromisoformat("2027-03-27T14:00:00+00:00"),
    )

    assert response.status_code == status_code, response.content
    stall.refresh_from_db()
    assert stall.description == description
