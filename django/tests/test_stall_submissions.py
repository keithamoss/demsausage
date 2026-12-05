"""Public stall create and resubmit only accept what the public forms send (A4, A5)."""

from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient

from demsausage.app.enums import StallStatus, StallSubmitterType
from demsausage.app.models import Stalls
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
# election without polling places loaded. `election` is added per test.
FORM_PAYLOADS = {
    StallSubmitterType.OWNER: {
        "name": "Test Primary School P&C",
        "description": "Sausages and cakes",
        "opening_hours": "8am to 2pm",
        "website": "",
        "noms": {"bbq": True, "cake": True},
        "email": "owner@example.com",
        "location_info": LOCATION_INFO,
        "submitter_type": "owner",
    },
    StallSubmitterType.TIPOFF: {
        "noms": {"bbq": True},
        "email": "tipoff@example.com",
        "tipoff_source": "online",
        "tipoff_source_other": "",
        "location_info": LOCATION_INFO,
        "submitter_type": "tipoff",
    },
    StallSubmitterType.TIPOFF_RUN_OUT: {
        "noms": {"bbq": True},
        "email": "tipoff@example.com",
        "tipoff_source": "other",
        "tipoff_source_other": "Walked past at lunch",
        "location_info": LOCATION_INFO,
        "submitter_type": "tipoff_run_out",
    },
    StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME: {
        "noms": {"nothing": True},
        "email": "tipoff@example.com",
        "tipoff_source": "other",
        "tipoff_source_other": "No stall here",
        "location_info": LOCATION_INFO,
        "submitter_type": "tipoff_red_cross_of_shame",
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
        patch("demsausage.app.signals.task_regenerate_cached_election_data"),
    ):
        yield


@pytest.fixture
def live_election(test_election):
    """The shared test election, made visible and held today (so run-out and
    red cross tip-offs are accepted)."""
    test_election.is_hidden = False
    test_election.election_day = timezone.now()
    test_election.save()
    return test_election


@pytest.mark.django_db
@pytest.mark.parametrize("submitter_type", list(FORM_PAYLOADS))
def test_create_accepts_the_form_payload_and_ignores_moderation_fields(
    live_election, submitter_type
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

    response = _client().post("/api/0.1/stalls/", payload, format="json", secure=True)

    assert response.status_code == 201, response.content
    stall = Stalls.objects.get()
    assert stall.submitter_type == submitter_type
    assert stall.status == StallStatus.PENDING
    assert stall.previous_status is None
    assert stall.triaged_on is None
    assert stall.triaged_by is None

    # The staff pending list must still load after this (doc 07 #2).
    client = _client()
    client.force_authenticate(user=moderator)
    pending = client.get(
        "/api/0.1/stalls/pending/", {"election_id": live_election.id}, secure=True
    )
    assert pending.status_code == 200


def _make_stall(election, status: str) -> Stalls:
    """Create an owner stall with the given status, as if already submitted."""
    return Stalls.objects.create(
        election=election,
        name="Test stall",
        description="Test",
        noms={"bbq": True},
        email="owner@example.com",
        location_info=LOCATION_INFO,
        submitter_type=StallSubmitterType.OWNER,
        status=status,
    )


def _resubmit(stall: Stalls, **changes):
    """PATCH update_and_resubmit with a valid token, as the edit form does."""
    token = "test-token"
    payload = {
        "token": token,
        "signature": make_confirmation_hash(stall.id, token),
        "name": "Edited stall",
        **changes,
    }
    return _client().patch(
        f"/api/0.1/stalls/{stall.id}/update_and_resubmit/",
        payload,
        format="json",
        secure=True,
    )


@pytest.mark.django_db
def test_resubmit_cannot_approve_a_pending_stall(live_election):
    stall = _make_stall(live_election, StallStatus.PENDING)

    response = _resubmit(
        stall,
        status=StallStatus.APPROVED,
        submitter_type=StallSubmitterType.TIPOFF,
    )

    assert response.status_code == 200, response.content
    stall.refresh_from_db()
    assert stall.name == "Edited stall"
    assert stall.status == StallStatus.PENDING
    assert stall.submitter_type == StallSubmitterType.OWNER


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StallStatus.APPROVED, StallStatus.DECLINED])
def test_resubmit_moves_a_triaged_stall_back_to_pending(live_election, status):
    stall = _make_stall(live_election, status)

    response = _resubmit(stall)

    assert response.status_code == 200, response.content
    stall.refresh_from_db()
    assert stall.name == "Edited stall"
    assert stall.status == StallStatus.PENDING
    assert stall.previous_status == status
    assert stall.owner_edit_timestamp is not None
