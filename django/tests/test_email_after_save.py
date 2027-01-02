"""
A stall is saved before its submitter is emailed, so a Mailgun failure never
loses a submission, an edit or an approval.

Real transactions (`transaction=True`), so `on_commit` callbacks run.
"""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from demsausage.app.enums import StallStatus
from demsausage.app.models import Elections, Stalls
from demsausage.app.sausage import mailgun

pytestmark = pytest.mark.django_db(transaction=True)

NSW_ELECTION_ID = 1  # synthetic_small: the NSW election
PENDING_STALL_ID = 10  # synthetic_small: pending, at a booth with no noms yet

LOCATION = {
    "name": "Synthetic Hall",
    "address": "1 Synthetic St",
    "state": "NSW",
    "geom": {"type": "Point", "coordinates": [151.2093, -33.8688]},
}
STALL = {
    "name": "Synthetic stall",
    "description": "Synthetic",
    "noms": {"bbq": True},
    "email": "owner@example.com",
    "submitter_type": "owner",
}


@pytest.fixture(autouse=True)
def election():
    call_command("loaddata", "synthetic_small", verbosity=0)
    Elections.objects.filter(id=NSW_ELECTION_ID).update(
        election_day=timezone.now() + timedelta(days=5)
    )
    with (
        patch("demsausage.app.signals.send_discord_webhook_message"),
        patch("demsausage.app.sausage.publishing.task_regenerate_cached_election_data"),
    ):
        yield


@pytest.fixture(autouse=True)
def mailgun_down(monkeypatch):
    """Mailgun refuses every email. Records the address and whether we'd saved yet."""
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://public.example")
    monkeypatch.setenv("PUBLIC_API_BASE_URL", "https://public.example/api")
    attempts = []

    def refuse(body):
        attempts.append((body["to"], connection.in_atomic_block))
        raise mailgun.MailgunException("Mailgun Error (500)")

    with patch.object(mailgun, "send", refuse):
        yield attempts


@pytest.fixture
def client():
    return APIClient(HTTP_X_REAL_IP="192.0.2.1", HTTP_X_FORWARDED_FOR="192.0.2.1")


@pytest.fixture
def admin_client(client):
    client.force_authenticate(User.objects.get())
    return client


def unofficial_stall():
    Elections.objects.filter(id=NSW_ELECTION_ID).update(polling_places_loaded=False)
    return Stalls.objects.create(
        election_id=NSW_ELECTION_ID, location_info=LOCATION, **STALL
    )


def assert_tried_once_after_saving(attempts, email, caplog):
    assert attempts == [(email, False)]
    # Sentry reports errors that are logged with their traceback.
    assert [r.exc_info[0] for r in caplog.records if r.levelname == "ERROR"] == [
        mailgun.MailgunException
    ]


def test_a_new_stall_is_saved(client, mailgun_down, caplog):
    Elections.objects.filter(id=NSW_ELECTION_ID).update(polling_places_loaded=False)
    before = Stalls.objects.count()

    response = client.post(
        "/api/0.1/stalls/",
        {**STALL, "election": NSW_ELECTION_ID, "location_info": LOCATION},
        format="json",
        secure=True,
    )

    assert response.status_code == 201, response.content
    assert Stalls.objects.count() == before + 1
    assert_tried_once_after_saving(mailgun_down, "owner@example.com", caplog)


def test_an_edit_is_saved(client, mailgun_down, caplog):
    stall = unofficial_stall()

    response = client.patch(
        f"/api/0.1/stalls/{stall.id}/update_and_resubmit/",
        {
            "token": "t",
            "signature": mailgun.make_confirmation_hash(stall.id, "t"),
            "name": "New name",
        },
        format="json",
        secure=True,
    )

    assert response.status_code == 200, response.content
    stall.refresh_from_db()
    assert stall.name == "New name"
    assert_tried_once_after_saving(mailgun_down, "owner@example.com", caplog)


def test_an_approval_is_saved(admin_client, mailgun_down, caplog):
    response = admin_client.post(
        f"/api/0.1/stalls/{PENDING_STALL_ID}/approve/",
        {"pollingPlaceNoms": {"noms": {"bbq": True}}},
        format="json",
        secure=True,
    )

    assert response.status_code == 200, response.content
    stall = Stalls.objects.get(id=PENDING_STALL_ID)
    assert stall.status == StallStatus.APPROVED
    assert_tried_once_after_saving(mailgun_down, stall.email, caplog)


def test_an_unofficial_approval_is_saved(admin_client, mailgun_down, caplog):
    stall = unofficial_stall()

    response = admin_client.post(
        f"/api/0.1/stalls/{stall.id}/approve_and_add/", format="json", secure=True
    )

    assert response.status_code == 200, response.content
    stall.refresh_from_db()
    assert stall.status == StallStatus.APPROVED
    assert stall.polling_place is not None
    assert_tried_once_after_saving(mailgun_down, "owner@example.com", caplog)
