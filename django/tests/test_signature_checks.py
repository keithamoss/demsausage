"""A7: signature checks on stall links and the Mailgun webhook."""

import time
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from demsausage.app.enums import StallSubmitterType
from demsausage.app.models import MailgunEvents, Stalls
from demsausage.app.permissions import StallEditingPermissions
from demsausage.app.sausage.mailgun import generate_signature, make_confirmation_hash

WEBHOOK_URL = "/api/0.1/mail/mailgun_webhook/"
OPT_OUT_URL = "/api/0.1/mail/opt_out/"


def _webhook_body(timestamp, token="synthetic-token", signature=None):
    """Build a Mailgun-shaped webhook body, signed with the test API key by default."""
    if signature is None:
        signature = generate_signature("x", f"{timestamp}{token}")
    return {
        "signature": {"timestamp": timestamp, "token": token, "signature": signature},
        "event-data": {"event": "delivered"},
    }


@pytest.fixture
def mailgun_key(monkeypatch):
    monkeypatch.setenv("MAILGUN_API_KEY", "x")


@pytest.fixture
def stall(test_election):
    with patch("demsausage.app.signals.send_discord_webhook_message"):
        return Stalls.objects.create(
            election=test_election,
            name="Test stall",
            description="Test",
            noms={"bbq": True},
            email="test@example.com",
            mail_confirmed=True,
            location_info={
                "name": "Test Hall",
                "address": "1 Test St",
                "state": "VIC",
                "geom": {"type": "Point", "coordinates": [144.9631, -37.8136]},
            },
        )


@pytest.mark.django_db
def test_webhook_with_valid_signature_is_recorded(mailgun_key):
    timestamp = str(int(time.time()))

    response = APIClient().post(
        WEBHOOK_URL, _webhook_body(timestamp), format="json", secure=True
    )

    assert response.status_code == 200
    assert MailgunEvents.objects.filter(event_type="delivered").count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(("age", "expected"), [(25, 200), (35, 406)])
def test_webhook_is_only_accepted_for_30_seconds(mailgun_key, age, expected):
    body = _webhook_body(str(int(time.time()) - age))

    response = APIClient().post(WEBHOOK_URL, body, format="json", secure=True)

    assert response.status_code == expected
    assert MailgunEvents.objects.count() == (1 if expected == 200 else 0)


@pytest.mark.django_db
def test_signed_webhook_with_nul_characters_is_recorded_without_them(mailgun_key):
    """Regression: a NUL in a signed event made Postgres raise (a 500)."""
    body = _webhook_body(str(int(time.time())))
    body["event-data"] = {
        "event": "deliv\x00ered",
        "message": {"headers": {"sub\x00ject": "Hi\x00 there"}},
    }

    response = APIClient().post(WEBHOOK_URL, body, format="json", secure=True)

    assert response.status_code == 200
    event = MailgunEvents.objects.get()
    assert event.event_type == "delivered"
    assert event.payload["message"]["headers"] == {"subject": "Hi there"}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"event-data": {"event": "delivered"}}, id="no-signature"),
        pytest.param(
            {"signature": _webhook_body("1")["signature"]}, id="no-event-data"
        ),
        pytest.param(_webhook_body("not-a-number"), id="non-numeric-timestamp"),
        pytest.param(_webhook_body(str(int(time.time()) - 3600)), id="stale"),
        pytest.param(
            _webhook_body(str(int(time.time())), signature="0" * 64), id="bad-signature"
        ),
        pytest.param({"signature": "oops", "event-data": "oops"}, id="not-objects"),
        pytest.param(
            _webhook_body(str(int(time.time())), token="\u2603", signature="0" * 64),
            id="non-latin-1-token",
        ),
        # Raw JSON: the test client can't encode a lone surrogate or 1e999 itself.
        pytest.param(
            f'{{"signature": {{"timestamp": "{int(time.time())}", "token": "t",'
            ' "signature": "\\ud800"}, "event-data": {"event": "delivered"}}',
            id="lone-surrogate-signature",
        ),
        pytest.param(
            '{"signature": {"timestamp": 1e999, "token": "t", "signature": "s"},'
            ' "event-data": {"event": "delivered"}}',
            id="infinite-timestamp",
        ),
        pytest.param(_webhook_body(10**400), id="huge-timestamp"),
        # A fresh fractional timestamp, signed for its integer part.
        pytest.param(
            _webhook_body(
                int(time.time()) + 0.5,
                signature=generate_signature("x", f"{int(time.time())}synthetic-token"),
            ),
            id="fractional-timestamp",
        ),
        *[
            pytest.param(
                {
                    **_webhook_body(str(int(time.time()))),
                    "event-data": {"event": event},
                },
                id=f"bad-event-{name}",
            )
            for name, event in [
                ("empty", ""),
                ("whitespace", "   "),
                ("object", {}),
                ("list", []),
            ]
        ],
        pytest.param({}, id="empty"),
        pytest.param([], id="list-body"),
    ],
)
def test_malformed_or_unsigned_webhook_gets_406(mailgun_key, body):
    if isinstance(body, str):
        response = APIClient().post(
            WEBHOOK_URL, body, content_type="application/json", secure=True
        )
    else:
        response = APIClient().post(WEBHOOK_URL, body, format="json", secure=True)

    assert response.status_code == 406
    assert MailgunEvents.objects.count() == 0


@pytest.mark.django_db
def test_opt_out_needs_a_valid_signature(stall):
    # nginx always sets X-Forwarded-For; the stall history signal reads it.
    client = APIClient(HTTP_X_FORWARDED_FOR="203.0.113.1")
    token = "synthetic-token"

    bad = client.get(
        OPT_OUT_URL,
        {"stall_id": stall.id, "token": token, "signature": "0" * 64},
        secure=True,
    )
    stall.refresh_from_db()
    assert bad.status_code != 200
    assert stall.mail_confirmed is True

    good = client.get(
        OPT_OUT_URL,
        {
            "stall_id": stall.id,
            "token": token,
            "signature": make_confirmation_hash(stall.id, token),
        },
        secure=True,
    )
    stall.refresh_from_db()
    assert good.status_code == 200
    assert stall.mail_confirmed is False


@pytest.mark.django_db
@pytest.mark.parametrize("action", ["retrieve", "update_and_resubmit"])
def test_stall_edit_links_need_a_valid_signature(stall, action):
    token = "synthetic-token"
    view = SimpleNamespace(action=action, get_object=lambda: stall)

    def allowed(signature):
        params = {"token": token, "signature": signature}
        request = SimpleNamespace(query_params=params, data=params)
        return StallEditingPermissions().has_permission(request, view)

    assert allowed(make_confirmation_hash(stall.id, token)) is True
    assert allowed("0" * 64) is False
    assert allowed(None) is False
    assert allowed(["not", "a", "string"]) is False


@pytest.mark.django_db
def test_stall_pages_refuse_the_public_without_a_valid_link(stall):
    """Through the real URLs: stalls hold the submitter's email."""
    # nginx always sets X-Forwarded-For; the stall history signal reads it.
    client = APIClient(HTTP_X_FORWARDED_FOR="203.0.113.1")
    url = f"/api/0.1/stalls/{stall.id}/"
    bad_link = {"token": "synthetic-token", "signature": "0" * 64}
    edit = {"name": "Changed"}

    responses = {
        "list": client.get("/api/0.1/stalls/", secure=True),
        "read": client.get(url, secure=True),
        "read, bad link": client.get(url, bad_link, secure=True),
        "edit, bad link": client.patch(
            f"{url}update_and_resubmit/",
            {**bad_link, **edit},
            format="json",
            secure=True,
        ),
        "update": client.patch(url, edit, format="json", secure=True),
        "delete": client.delete(url, secure=True),
    }

    assert {name: r.status_code for name, r in responses.items()} == dict.fromkeys(
        responses, 403
    )
    assert Stalls.objects.get(id=stall.id).name == "Test stall"


@pytest.mark.django_db
def test_stall_can_be_read_with_its_own_link(stall):
    stall.election.is_hidden = False
    stall.election.election_day = timezone.now() + timedelta(days=5)
    stall.election.save()
    stall.submitter_type = StallSubmitterType.OWNER
    stall.save()
    token = "synthetic-token"

    response = APIClient().get(
        f"/api/0.1/stalls/{stall.id}/",
        {"token": token, "signature": make_confirmation_hash(stall.id, token)},
        secure=True,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Test stall"


def test_links_already_emailed_keep_working(monkeypatch):
    """The signature was worked out separately, with openssl, for stall 712 and token 3456."""
    monkeypatch.setenv("SECRET_KEY", "test-not-secret")

    assert make_confirmation_hash(712, "3456") == (
        "16e5c72b95de7f67d65b617de6e2dbc97c92f22ea6004eb60f335af677c3ce3e"
    )
