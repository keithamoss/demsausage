"""A23: the public site's writes reach Django cross-origin through the `backend.` host."""

import importlib.util
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.contrib.gis.geos import Polygon
from django.db import OperationalError
from django.test import Client, override_settings
from django.utils import timezone

from demsausage import settings as settings_module
from demsausage.app.enums import PollingPlaceJurisdiction
from demsausage.app.models import Elections, Stalls

PUBLIC_ORIGIN = "https://democracysausage.org"
ADMIN_ORIGIN = "https://admin.democracysausage.org"
BACKEND_HOST = "backend.democracysausage.org"

# What settings.py builds from production's ALLOWED_HOSTS_AND_WHITELIST and
# PUBLIC_SITE_ORIGINS: the public origin is left out of the CORS and CSRF lists.
backend_settings = override_settings(
    ALLOWED_HOSTS=[BACKEND_HOST, "democracysausage.org", "admin.democracysausage.org"],
    PUBLIC_SITE_ORIGINS=[PUBLIC_ORIGIN],
    CORS_ALLOWED_ORIGINS=[f"https://{BACKEND_HOST}", ADMIN_ORIGIN],
    CSRF_TRUSTED_ORIGINS=[f"https://{BACKEND_HOST}", ADMIN_ORIGIN],
)


@pytest.fixture
def client() -> Client:
    """A client that talks to the backend host over HTTPS, with the headers nginx adds."""
    return Client(
        HTTP_HOST=BACKEND_HOST,
        HTTP_X_FORWARDED_PROTO="https",
        HTTP_X_FORWARDED_FOR="192.0.2.1",  # A documentation address (RFC 5737).
    )


@pytest.fixture
def open_election(db) -> Elections:
    """A visible election, a week away, with no polling places loaded yet."""
    geom = Polygon.from_bbox((110.0, -45.0, 170.0, -9.0))
    geom.srid = 4326
    return Elections.objects.create(
        name="Synthetic Election",
        short_name="synthetic",
        is_test=True,
        is_hidden=False,
        is_primary=False,
        is_federal=False,
        is_state=True,
        polling_places_loaded=False,
        election_day=timezone.now() + timedelta(days=7),
        jurisdiction=PollingPlaceJurisdiction.NSW,
        geom=geom,
    )


def stall_payload(election: Elections) -> dict:
    """An owner's stall submission, as the public site's form sends it."""
    return {
        "name": "Synthetic School P&C",
        "description": "Sausages and cake",
        "noms": {"bbq": True, "cake": True},
        "location_info": {
            "name": "Synthetic Public School",
            "address": "1 Example Street, Exampleville NSW 2000",
            "state": "NSW",
            "geom": {"type": "Point", "coordinates": [151.2, -33.8]},
        },
        "email": "owner@example.com",
        "election": election.id,
        "submitter_type": "owner",
    }


def test_settings_keep_the_public_origin_out_of_the_admin_lists(monkeypatch):
    # Listed in both by mistake: PUBLIC_SITE_ORIGINS wins.
    monkeypatch.setenv("PUBLIC_SITE_ORIGINS", PUBLIC_ORIGIN)
    monkeypatch.setenv("ALLOWED_HOSTS_AND_WHITELIST", f"{PUBLIC_ORIGIN},{ADMIN_ORIGIN}")
    # Run settings.py again as a fresh module, so it reads these values.
    spec = importlib.util.spec_from_file_location(
        "settings_copy", settings_module.__file__
    )
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)

    assert loaded.PUBLIC_SITE_ORIGINS == [PUBLIC_ORIGIN]
    assert loaded.CORS_ALLOWED_ORIGINS == [ADMIN_ORIGIN]
    assert loaded.CSRF_TRUSTED_ORIGINS == [ADMIN_ORIGIN]


@backend_settings
@pytest.mark.parametrize(
    ("method", "path"),
    [
        pytest.param("POST", "/api/0.1/stalls/", id="submit"),
        pytest.param("GET", "/api/0.1/stalls/1/", id="open-edit-link"),
        pytest.param("PATCH", "/api/0.1/stalls/1/update_and_resubmit/", id="save-edit"),
        pytest.param("GET", "/api/0.1/mail/opt_out/", id="opt-out"),
    ],
)
def test_preflight_from_public_origin_is_allowed(client, method, path):
    response = client.options(
        path,
        HTTP_ORIGIN=PUBLIC_ORIGIN,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD=method,
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type",
    )

    assert response.status_code == 200
    assert response["Access-Control-Allow-Origin"] == PUBLIC_ORIGIN
    assert method in response["Access-Control-Allow-Methods"]
    assert "content-type" in response["Access-Control-Allow-Headers"]
    assert response["Access-Control-Max-Age"] == "7200"
    assert "Access-Control-Allow-Credentials" not in response


@backend_settings
@patch("demsausage.app.views.stall_views.send_stall_submitted_email")
def test_stall_submission_from_public_origin_succeeds(
    mock_email, client, open_election
):
    response = client.post(
        "/api/0.1/stalls/",
        stall_payload(open_election),
        content_type="application/json",
        HTTP_ORIGIN=PUBLIC_ORIGIN,
    )

    assert response.status_code == 201
    assert response["Access-Control-Allow-Origin"] == PUBLIC_ORIGIN
    assert "Access-Control-Allow-Credentials" not in response
    assert Stalls.objects.filter(election=open_election).count() == 1


@backend_settings
def test_public_origin_gets_no_cors_outside_the_public_write_paths(client):
    response = client.options(
        "/api/0.1/stalls/pending/",
        HTTP_ORIGIN=PUBLIC_ORIGIN,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
    )

    assert "Access-Control-Allow-Origin" not in response


@backend_settings
def test_public_origin_is_not_csrf_trusted(db):
    # An authenticated request from the public origin fails Django's CSRF origin check.
    client = Client(
        enforce_csrf_checks=True,
        HTTP_HOST=BACKEND_HOST,
        HTTP_X_FORWARDED_PROTO="https",
    )
    client.force_login(User.objects.create_user("synthetic-admin"))
    # A valid token, so only the origin check can fail.
    token = "a" * 32
    client.cookies["csrftoken"] = token

    response = client.post(
        "/api/0.1/stalls/1/approve_and_add/",
        HTTP_ORIGIN=PUBLIC_ORIGIN,
        HTTP_X_CSRFTOKEN=token,
    )

    assert response.status_code == 403
    assert "Origin checking failed" in response.json()["detail"]


@backend_settings
def test_admin_origin_keeps_credentialed_cors(client):
    response = client.options(
        "/api/0.1/stalls/pending/",
        HTTP_ORIGIN=ADMIN_ORIGIN,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
    )

    assert response["Access-Control-Allow-Origin"] == ADMIN_ORIGIN
    assert response["Access-Control-Allow-Credentials"] == "true"


@backend_settings
def test_request_from_another_origin_gets_no_cors_headers(client):
    response = client.options(
        "/api/0.1/stalls/",
        HTTP_ORIGIN="https://example.com",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
    )

    assert "Access-Control-Allow-Origin" not in response


@backend_settings
@pytest.mark.parametrize("method", ["get", "head"])
def test_health_returns_ok(client, db, method):
    response = getattr(client, method)("/api/0.1/health/")

    assert response.status_code == 200
    if method == "get":
        assert response.json() == {"ok": True}


@backend_settings
def test_health_returns_503_when_the_database_query_fails(client, db):
    with patch(
        "django.db.backends.utils.CursorWrapper.execute",
        side_effect=OperationalError("connection refused"),
    ):
        response = client.get("/api/0.1/health/")

    assert response.status_code == 503
    assert response.json() == {"ok": False}
