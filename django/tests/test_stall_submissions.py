"""Public stall create and resubmit only accept what the public forms send (A4, A5)."""

from datetime import datetime, time
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.contrib.gis.geos import Point
from django.utils import timezone
from rest_framework.test import APIClient

from demsausage.app.enums import PollingPlaceStatus, StallStatus, StallSubmitterType
from demsausage.app.models import Elections, PollingPlaces, Stalls
from demsausage.app.sausage.elections import PERTH, get_local_date
from demsausage.app.sausage.mailgun import make_confirmation_hash

LOCATION_INFO = {
    "geom": {"type": "Point", "coordinates": [151.2093, -33.8688]},
    "name": "Test Hall",
    "address": "1 Test St, Testville NSW 2000",
    "state": "NSW",
}

# The payload each public-redesign form sends (stallOwnerForm.tsx,
# stallTipOffForm.tsx, stallTipOffFormRunOut.tsx,
# stallTipOffRedCrossOfShameForm.tsx, via addStallStallCreatorForm.tsx) for an
# election without polling places loaded. `election` is added per test, and
# for an election with polling places loaded `location_info` is swapped for
# `polling_place`.
FORM_PAYLOADS = {
    StallSubmitterType.OWNER: {
        "name": "Test Primary School P&C",
        "description": "Sausages and cakes",
        "opening_hours": "8am to 2pm",
        "website": "",
        "noms": {"bbq": True, "cake": True},
        "email": "owner@example.com",
        "location_info": LOCATION_INFO,
        "submitter_type": StallSubmitterType.OWNER,
    },
    StallSubmitterType.TIPOFF: {
        "noms": {"bbq": True},
        "email": "tipoff@example.com",
        "tipoff_source": "online",
        "tipoff_source_other": "",
        "location_info": LOCATION_INFO,
        "submitter_type": StallSubmitterType.TIPOFF,
    },
    StallSubmitterType.TIPOFF_RUN_OUT: {
        "noms": {"bbq": True},
        "email": "tipoff@example.com",
        "tipoff_source": "other",
        "tipoff_source_other": "Walked past at lunch",
        "location_info": LOCATION_INFO,
        "submitter_type": StallSubmitterType.TIPOFF_RUN_OUT,
    },
    StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME: {
        "noms": {"nothing": True},
        "email": "tipoff@example.com",
        "tipoff_source": "other",
        "tipoff_source_other": "No stall here",
        "location_info": LOCATION_INFO,
        "submitter_type": StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME,
    },
}


def _client() -> APIClient:
    """An API client that looks like a request through nginx, which always sets
    X-Forwarded-For (stall history records it). 192.0.2.1 is a documentation
    address."""
    return APIClient(HTTP_X_FORWARDED_FOR="192.0.2.1")


@pytest.fixture(autouse=True)
def patch_side_effects():
    """Stop the API calls from sending email or Discord messages."""
    with (
        patch("demsausage.app.views.stall_views.send_stall_submitted_email"),
        patch("demsausage.app.views.stall_views.send_stall_edited_email"),
        patch("demsausage.app.signals.send_discord_webhook_message"),
        patch("demsausage.rq.jobs.task_regenerate_cached_election_data.delay"),
    ):
        yield


@pytest.fixture
def live_election(test_election):
    """The shared test election, made visible and held today where its NSW booth
    is (so run-out and red cross tip-offs are accepted at any hour), saved as
    midnight Perth like admin does."""
    test_election.is_hidden = False
    test_election.election_day = datetime.combine(
        get_local_date("NSW"), time(), tzinfo=PERTH
    )
    test_election.save()
    return test_election


@pytest.mark.django_db
@pytest.mark.parametrize("polling_places_loaded", [False, True])
@pytest.mark.parametrize("submitter_type", list(FORM_PAYLOADS))
def test_create_accepts_the_form_payload_and_ignores_moderation_fields(
    live_election, submitter_type, polling_places_loaded
):
    moderator = User.objects.create_user(username="moderator", first_name="Mod")
    payload = {
        **FORM_PAYLOADS[submitter_type],
        "election": live_election.id,
        "status": StallStatus.APPROVED,
        "previous_status": StallStatus.DECLINED,
        "triaged_on": timezone.now().isoformat(),
        "triaged_by": moderator.id,
    }

    polling_place = None
    if polling_places_loaded:
        live_election.polling_places_loaded = True
        live_election.save()
        polling_place = PollingPlaces.objects.create(
            election=live_election,
            name="Test Hall",
            address="1 Test St, Testville NSW 2000",
            state="NSW",
            wheelchair_access="Full",
            geom=Point(151.2093, -33.8688, srid=4326),
            status=PollingPlaceStatus.ACTIVE,
        )
        del payload["location_info"]
        payload["polling_place"] = polling_place.id

    response = _client().post("/api/0.1/stalls/", payload, format="json", secure=True)

    assert response.status_code == 201, response.content
    stall = Stalls.objects.get()
    assert stall.submitter_type == submitter_type
    assert stall.status == StallStatus.PENDING
    assert stall.previous_status is None
    assert stall.triaged_on is None
    assert stall.triaged_by is None
    assert stall.polling_place == polling_place

    # The staff pending list and booth history must still load (doc 07 #2).
    client = _client()
    client.force_authenticate(user=moderator)
    pending = client.get(
        "/api/0.1/stalls/pending/", {"election_id": live_election.id}, secure=True
    )
    assert pending.status_code == 200
    if polling_place is not None:
        history = client.get(
            f"/api/0.1/polling_places/{polling_place.id}/history/", secure=True
        )
        assert history.status_code == 200


def _make_stall(election, status: str, submitter_type: str) -> Stalls:
    """Create a stall with the given status and submitter type, as if already
    submitted."""
    return Stalls.objects.create(
        election=election,
        name="Test stall",
        description="Test",
        noms={"bbq": True},
        email="owner@example.com",
        location_info=LOCATION_INFO,
        submitter_type=submitter_type,
        status=status,
    )


def _resubmit(stall: Stalls, **changes):
    """PATCH update_and_resubmit with a valid token, as the edit form does."""
    token = "test-token"
    payload = {
        "token": token,
        "signature": make_confirmation_hash(stall.id, token),
        "email": "edited@example.com",
        **changes,
    }
    return _client().patch(
        f"/api/0.1/stalls/{stall.id}/update_and_resubmit/",
        payload,
        format="json",
        secure=True,
    )


# Run-out and red cross tip-offs can't be edited, so only these two types resubmit.
EDITABLE_TYPES = [StallSubmitterType.OWNER, StallSubmitterType.TIPOFF]


@pytest.mark.django_db
def test_create_rejects_a_polling_place_from_another_election(live_election):
    """Regression: a booth from a different election was accepted."""
    other = Elections.objects.create(
        name="Other Election",
        short_name="other_election",
        geom=live_election.geom,
        election_day=live_election.election_day,
        jurisdiction=live_election.jurisdiction,
        polling_places_loaded=True,
    )
    live_election.polling_places_loaded = True
    live_election.save()
    booth = PollingPlaces.objects.create(
        election=other,
        name="Other Hall",
        address="2 Test St, Testville NSW 2000",
        state="NSW",
        wheelchair_access="Full",
        geom=Point(151.2093, -33.8688, srid=4326),
        status=PollingPlaceStatus.ACTIVE,
    )
    payload = {
        **FORM_PAYLOADS[StallSubmitterType.OWNER],
        "election": live_election.id,
        "polling_place": booth.id,
    }
    del payload["location_info"]

    response = _client().post("/api/0.1/stalls/", payload, format="json", secure=True)

    assert response.status_code == 400
    assert not Stalls.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("submitter_type", EDITABLE_TYPES)
def test_resubmit_cannot_approve_a_pending_stall(live_election, submitter_type):
    stall = _make_stall(live_election, StallStatus.PENDING, submitter_type)

    response = _resubmit(
        stall,
        status=StallStatus.APPROVED,
        submitter_type=StallSubmitterType.TIPOFF_RUN_OUT,
    )

    assert response.status_code == 200, response.content
    stall.refresh_from_db()
    assert stall.email == "edited@example.com"
    assert stall.status == StallStatus.PENDING
    assert stall.submitter_type == submitter_type


@pytest.mark.django_db
@pytest.mark.parametrize("submitter_type", EDITABLE_TYPES)
@pytest.mark.parametrize("status", [StallStatus.APPROVED, StallStatus.DECLINED])
def test_resubmit_moves_a_triaged_stall_back_to_pending(
    live_election, status, submitter_type
):
    stall = _make_stall(live_election, status, submitter_type)

    response = _resubmit(stall)

    assert response.status_code == 200, response.content
    stall.refresh_from_db()
    assert stall.email == "edited@example.com"
    assert stall.status == StallStatus.PENDING
    assert stall.previous_status == status
    assert stall.owner_edit_timestamp is not None
