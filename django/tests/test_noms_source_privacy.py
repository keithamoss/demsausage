"""
A9: `PollingPlaceNoms.source` can hold emails and URLs, so only admins see it.

Uses synthetic data only.
"""

import csv
import io
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.contrib.gis.geos import Point
from rest_framework.test import APIClient

from demsausage.app.enums import PollingPlaceStatus, StallStatus
from demsausage.app.models import PollingPlaceNoms, PollingPlaces, Stalls
from demsausage.app.serializers import PendingStallsPollingPlacesInfoWithNomsSerializer

SOURCE = "synthetic-source-marker"


@pytest.fixture(autouse=True)
def quiet_side_effects():
    """Stop saves from posting to Discord, queueing cache rebuilds or sending email."""
    with (
        patch("demsausage.app.signals.send_discord_webhook_message"),
        patch("demsausage.rq.jobs.task_regenerate_cached_election_data.delay"),
        patch("demsausage.app.views.stall_views.send_stall_approved_email"),
    ):
        yield


@pytest.fixture
def polling_place(test_election):
    """An active polling place whose stall record has a `source`."""
    noms = PollingPlaceNoms.objects.create(noms={"bbq": True}, source=SOURCE)
    return PollingPlaces.objects.create(
        election=test_election,
        name="Synthetic Hall",
        premises="Synthetic Premises",
        address="1 Test St, Testville VIC 1234",
        state="VIC",
        wheelchair_access="Full",
        geom=Point(144.9631, -37.8136, srid=4326),
        status=PollingPlaceStatus.ACTIVE,
        ec_id=1234,
        noms=noms,
    )


@pytest.fixture
def stall(test_election, polling_place):
    """A pending stall submission at `polling_place`."""
    return Stalls.objects.create(
        election=test_election,
        name="Synthetic stall",
        description="Test",
        noms={"bbq": True, "cake": True},
        email="submitter@example.com",
        status=StallStatus.PENDING,
        polling_place=polling_place,
    )


@pytest.fixture
def admin_client():
    client = APIClient()
    client.force_authenticate(user=User.objects.create_user(username="admin"))
    # The history signal reads this header, which nginx always sets (fixed in A3).
    client.credentials(HTTP_X_FORWARDED_FOR="192.0.2.1")
    return client


def _keys(value) -> set[str]:
    """Every dict key anywhere in a decoded JSON value."""
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


@pytest.mark.django_db
def test_public_routes_never_include_source(test_election, polling_place, stall):
    e = test_election.id
    routes = {
        "map": f"/api/0.1/map/?election_id={e}",
        "search": f"/api/0.1/polling_places/search/?election_id={e}&search_term=Synthetic",
        "by_ids": f"/api/0.1/polling_places/search/?election_id={e}&ids={polling_place.id}",
        "lookup": f"/api/0.1/polling_places/lookup/?election_id={e}&ec_id=1234",
        "stall_lookup": f"/api/0.1/polling_places/stall_lookup/?stall_id={stall.id}",
        "nearby": f"/api/0.1/polling_places/nearby/?election_id={e}&lonlat=144.9631,-37.8136",
        "nearby_bbox": f"/api/0.1/polling_places/nearby_bbox/?election_id={e}&lonlat=144.9631,-37.8136",
        "export": f"/api/0.1/export/?election_id={e}",
    }

    for name, url in routes.items():
        response = APIClient().get(url, secure=True)

        assert response.status_code == 200, name
        # Each route must actually return the stall, or the check below proves nothing.
        assert "Synthetic Hall".encode() in response.content, name
        assert SOURCE.encode() not in response.content, name
        assert not [k for k in _keys(response.json()) if k.endswith("source")], name


@pytest.mark.django_db
def test_admin_polling_places_and_csv_include_source(
    admin_client, test_election, polling_place
):
    url = f"/api/0.1/polling_places/?election_id={test_election.id}"

    response = admin_client.get(url, secure=True)
    assert response.json()[0]["stall"]["source"] == SOURCE

    response = admin_client.get(url + "&format=csv", secure=True)
    rows = list(csv.DictReader(io.StringIO(response.content.decode())))
    assert rows[0]["stall.source"] == SOURCE


@pytest.mark.django_db
def test_pending_stalls_show_source_to_admins(polling_place, stall):
    data = PendingStallsPollingPlacesInfoWithNomsSerializer(polling_place).data

    assert data["stall"]["source"] == SOURCE


@pytest.mark.django_db
def test_admin_save_writes_source(admin_client, polling_place):
    response = admin_client.patch(
        f"/api/0.1/polling_places/{polling_place.id}/",
        {"stall": {"noms": {"cake": True}, "source": "Facebook Research Task"}},
        format="json",
        secure=True,
    )

    assert response.status_code == 200
    polling_place.noms.refresh_from_db()
    assert polling_place.noms.source == "Facebook Research Task"


@pytest.mark.django_db
def test_approving_a_stall_keeps_its_source(admin_client, polling_place, stall):
    # admin-redesign sends the noms form back, `source` included. A new value
    # proves the write wasn't dropped.
    response = admin_client.post(
        f"/api/0.1/stalls/{stall.id}/approve/",
        {
            "pollingPlaceNoms": {
                "noms": {"bbq": True, "cake": True},
                "source": "Approved source",
            },
            "approvalType": "merged by hand",
        },
        format="json",
        secure=True,
    )

    assert response.status_code == 200
    polling_place.noms.refresh_from_db()
    assert polling_place.noms.noms == {"bbq": True, "cake": True}
    assert polling_place.noms.source == "Approved source"
