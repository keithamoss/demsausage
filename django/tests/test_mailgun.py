import os
import re
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.contrib.gis.geos import Point
from django.utils import timezone
from django.utils.html import escape
from rest_framework.test import APIClient

from demsausage.app.enums import (
    PollingPlaceStatus,
    StallSubmitterType,
    StallTipOffSource,
)
from demsausage.app.models import PollingPlaceNoms, PollingPlaces, Stalls
from demsausage.app.sausage import mailgun

SNAPSHOT = os.path.join(
    os.path.dirname(__file__), "fixtures", "mail", "stall_submitted_owner.html"
)

HOSTILE_VALUES = [
    "<script>alert(1)</script>",
    '<a href="https://phish.example">Click</a>',
    'Say "hello"',
]


def make_stall(**overrides):
    """A synthetic unofficial stall, as send_stall_*_email() reads it."""
    stall = {
        "id": 42,
        "election": SimpleNamespace(polling_places_loaded=False, name="NSW 2027"),
        "polling_place": None,
        "location_info": {"name": "Example Public School", "address": "1 Test St"},
        "submitter_type": StallSubmitterType.OWNER,
        "tipoff_source": StallTipOffSource.Other,
        "tipoff_source_other": "A friend",
        "name": "Example P&C sizzle",
        "description": "Sausages and cakes",
        "opening_hours": "8am to 2pm",
        "website": "https://example.com/stall",
        "noms": {"bbq": True, "cake": True},
        "email": "owner@example.com",
    }
    stall.update(overrides)
    return SimpleNamespace(**stall)


@pytest.fixture
def sent(mocker, monkeypatch):
    """Capture the emails passed to mailgun.send(), with a fixed edit link token."""
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://public.example")
    mocker.patch.object(mailgun, "getrandbits", return_value=123)
    mocker.patch.object(mailgun, "make_confirmation_hash", return_value="sig")
    return mocker.patch.object(mailgun, "send", return_value=True)


def html_of(sent):
    return sent.call_args.args[0]["html"]


def test_stall_submitted_owner_email_matches_snapshot(sent):
    mailgun.send_stall_submitted_email(make_stall())

    with open(SNAPSHOT) as f:
        assert html_of(sent) == f.read()


@pytest.mark.parametrize("value", HOSTILE_VALUES)
@pytest.mark.parametrize(
    "field", ["name", "description", "opening_hours", "location_name", "address"]
)
def test_owner_email_escapes_user_input(sent, field, value):
    if field == "location_name":
        stall = make_stall(location_info={"name": value, "address": "1 Test St"})
    elif field == "address":
        stall = make_stall(location_info={"name": "School", "address": value})
    else:
        stall = make_stall(**{field: value})

    mailgun.send_stall_submitted_email(stall)

    html = html_of(sent)
    assert value not in html
    assert escape(value) in html


@pytest.mark.parametrize("value", HOSTILE_VALUES)
def test_tipoff_email_escapes_tipoff_source(sent, value):
    stall = make_stall(
        submitter_type=StallSubmitterType.TIPOFF, tipoff_source_other=value
    )

    mailgun.send_stall_submitted_email(stall)

    html = html_of(sent)
    assert value not in html
    assert escape(value) in html


def test_website_with_quotes_is_escaped(sent):
    website = 'https://example.com/"><script>alert(1)</script>'

    mailgun.send_stall_submitted_email(make_stall(website=website))

    assert "<script>" not in html_of(sent)
    assert escape(website) in html_of(sent)


@pytest.mark.parametrize(
    "website",
    [
        "javascript:alert(1)",
        "ftp://example.com",
        "example.com",
        "https://",
        "https://:80",
        "https://[",
    ],
)
def test_website_that_is_not_http_is_left_out(sent, website):
    mailgun.send_stall_submitted_email(make_stall(website=website))

    assert "Stall Website:  <br />" in html_of(sent)


@pytest.mark.django_db
def test_editing_a_stall_emails_a_working_promotion_link(
    test_election, mocker, monkeypatch
):
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://public.example")
    mocker.patch("demsausage.app.signals.send_discord_webhook_message")
    mocker.patch("demsausage.rq.jobs.task_regenerate_cached_election_data.delay")
    sent = mocker.patch.object(mailgun, "send", return_value=True)

    test_election.is_hidden = False
    test_election.polling_places_loaded = True
    test_election.election_day = timezone.now() + timedelta(days=5)
    test_election.save()
    # The promotion link is only for booths that already have a stall on the map.
    booth = PollingPlaces.objects.create(
        election=test_election,
        name="Example Public School",
        premises="School Hall",
        address="1 Test St",
        state="NSW",
        wheelchair_access="Full",
        geom=Point(151.2093, -33.8688, srid=4326),
        status=PollingPlaceStatus.ACTIVE,
        noms=PollingPlaceNoms.objects.create(noms={"bbq": True}),
    )
    stall = Stalls.objects.create(
        election=test_election,
        polling_place=booth,
        name="Test stall",
        description="Test",
        noms={"bbq": True},
        email="owner@example.com",
        submitter_type=StallSubmitterType.OWNER,
    )
    token = "test-token"

    response = APIClient(
        HTTP_X_REAL_IP="192.0.2.1", HTTP_X_FORWARDED_FOR="192.0.2.1"
    ).patch(
        f"/api/0.1/stalls/{stall.id}/update_and_resubmit/",
        {
            "token": token,
            "signature": mailgun.make_confirmation_hash(stall.id, token),
            "name": "<b>Stall</b>",
        },
        format="json",
        secure=True,
    )

    assert response.status_code == 200, response.content
    html = html_of(sent)
    # A real link, whose text is its own address.
    assert re.search(r'<a href="(https://public\.example/[^"]+)">\1</a>', html)
    # What the submitter typed is still shown as text.
    assert "&lt;b&gt;Stall&lt;/b&gt;" in html


# A10: the staging allowlist and timeouts in send()


@pytest.fixture
def post(mocker):
    return mocker.patch.object(
        mailgun.requests, "post", return_value=SimpleNamespace(status_code=200)
    )


def email(to):
    return {"to": to, "subject": "Test", "html": "<p>Test</p>"}


def test_staging_sends_only_to_allowlisted_addresses(post, monkeypatch, caplog):
    monkeypatch.setenv("ENVIRONMENT", "STAGING")
    monkeypatch.setenv("EMAIL_ALLOWLIST", "Tester@example.com, other@example.com")

    assert mailgun.send(email("tester@example.com, someone@example.org")) is True

    assert post.call_args.kwargs["data"]["to"] == "tester@example.com"
    assert "Skipped 1 email recipient(s)" in caplog.text
    assert "someone@example.org" not in caplog.text


def test_staging_skips_email_with_no_allowlisted_address(post, monkeypatch, caplog):
    monkeypatch.setenv("ENVIRONMENT", "STAGING")
    monkeypatch.setenv("EMAIL_ALLOWLIST", "tester@example.com")

    assert mailgun.send(email("someone@example.org")) is True

    post.assert_not_called()
    assert "someone@example.org" not in caplog.text


def test_staging_without_allowlist_sends_nothing(post, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "STAGING")
    monkeypatch.delenv("EMAIL_ALLOWLIST", raising=False)

    mailgun.send(email("someone@example.org"))

    post.assert_not_called()


def test_production_ignores_allowlist_and_sets_timeout(post, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "PRODUCTION")
    monkeypatch.setenv("EMAIL_ALLOWLIST", "tester@example.com")

    mailgun.send(email("someone@example.org"))

    assert post.call_args.kwargs["data"]["to"] == "someone@example.org"
    assert post.call_args.kwargs["timeout"] == (5, 10)


# A22: stall emails link to the booth. Expected paths are the site's
# getPollingPlacePermalinkFromProps() output (pollingPlaceHelpers.ts) on the same input.

BOOTH_CASES = [
    (
        "Example Public School",
        "School Hall",
        "/nsw_2027/polling_places/Example_Public_School/School_Hall/NSW/",
    ),
    (
        "Example Public School",
        "",
        "/nsw_2027/polling_places/Example_Public_School/NSW/",
    ),
    (
        "St Mary's P&C / Hall",
        "Hall\tA (rear)",
        "/nsw_2027/polling_places/St_Mary's_P%26C_%2F_Hall/Hall_A_(rear)/NSW/",
    ),
]


def make_booth_stall(name, premises, **overrides):
    """A stall at an active polling place with the given name and premises."""
    polling_place = SimpleNamespace(
        name=name,
        premises=premises,
        state="NSW",
        status=mailgun.PollingPlaceStatus.ACTIVE,
        noms=SimpleNamespace(deleted=False),
    )
    return make_stall(polling_place=polling_place, **overrides)


@pytest.mark.parametrize("name,premises,path", BOOTH_CASES)
def test_booth_permalink_matches_site(sent, name, premises, path):
    stall = make_booth_stall(name, premises)

    assert mailgun.get_booth_permalink(stall) == f"https://public.example{path}"


@pytest.mark.parametrize(
    "submitter_type",
    [
        StallSubmitterType.OWNER,
        StallSubmitterType.TIPOFF,
        StallSubmitterType.TIPOFF_RUN_OUT,
        StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME,
    ],
)
@pytest.mark.parametrize("name,premises,path", BOOTH_CASES)
def test_approved_email_links_to_booth(sent, submitter_type, name, premises, path):
    stall = make_booth_stall(name, premises, submitter_type=submitter_type)

    mailgun.send_stall_approved_email(stall)

    # Escaped once for HTML, with the percent-encoding left as is.
    assert escape(f"https://public.example{path}") in html_of(sent)


def test_approved_email_without_polling_place_links_to_election_map(sent):
    mailgun.send_stall_approved_email(make_stall())

    assert 'href="https://public.example/nsw_2027/"' in html_of(sent)


@pytest.mark.parametrize("name,premises,path", BOOTH_CASES)
def test_edited_promotion_links_to_booth(sent, name, premises, path):
    html = mailgun.get_edited_stall_promotion_html(
        make_booth_stall(name, premises), "Share it:"
    )

    assert f'href="{escape(f"https://public.example{path}")}"' in html


def test_edited_promotion_without_polling_place_has_no_link(sent):
    assert mailgun.get_edited_stall_promotion_html(make_stall(), "Share it:") == ""
