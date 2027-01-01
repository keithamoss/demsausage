"""
A25: the public-only read views are gone, the kept lookups need a login, and
the election stats cache still works on Django's local-memory cache.
"""

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from demsausage.app.models import PollingPlaces, Stalls
from demsausage.app.sausage.elections import get_election_stats_cache_key

pytestmark = pytest.mark.django_db

# synthetic_small: 1 is the open NSW election, 2 a past federal election.
NSW, FEDERAL = 1, 2

REMOVED_ROUTES = [
    "/api/0.1/map/?election_id=1",
    "/api/0.1/export/?election_id=1",
    "/api/0.1/elections/public/",
    "/api/0.1/elections/upcoming/",
    "/api/0.1/map_image/1/",
    "/api/0.1/map_image/",
    "/api/0.1/current_map_image/",
]


@pytest.fixture
def synthetic_small():
    call_command("loaddata", "synthetic_small", verbosity=0)


@pytest.fixture
def admin_client():
    client = APIClient()
    client.force_authenticate(User.objects.create(username="admin-reader"))
    return client


def lookup_urls() -> list[str]:
    """The six lookups kept for admin, with parameters that find something."""
    booth = (
        PollingPlaces.objects.filter(election_id=NSW, status="Active")
        .order_by("id")
        .first()
    )
    stall = Stalls.objects.filter(polling_place__isnull=False).order_by("id").first()
    lonlat = f"{booth.geom.x},{booth.geom.y}"
    return [
        f"/api/0.1/polling_places/search/?election_id={NSW}&ids={booth.id}",
        f"/api/0.1/polling_places/lookup/?election_id={NSW}&ec_id={booth.ec_id}",
        f"/api/0.1/polling_places/stall_lookup/?stall_id={stall.id}",
        f"/api/0.1/polling_places/nearby_bbox/?election_id={NSW}&lonlat={lonlat}",
        f"/api/0.1/polling_places/nearby/?election_id={NSW}&lonlat={lonlat}",
        f"/api/0.1/elections/{FEDERAL}/stats/",
    ]


@pytest.mark.parametrize("path", REMOVED_ROUTES)
def test_removed_routes_are_not_found(synthetic_small, admin_client, path):
    assert admin_client.get(path, secure=True).status_code == 404


@pytest.mark.parametrize("path", REMOVED_ROUTES)
def test_removed_routes_serve_nothing_anonymously(synthetic_small, path):
    # elections/public/ and upcoming/ now match elections/{pk}/, which needs
    # a login, so anonymous users get 403 there rather than 404.
    assert APIClient().get(path, secure=True).status_code in (403, 404)


def test_clear_cache_action_is_gone(synthetic_small, admin_client):
    response = admin_client.delete(
        "/api/0.1/map/clear_cache/", {"election_id": NSW}, format="json", secure=True
    )
    assert response.status_code == 404


def test_lookups_need_a_login(synthetic_small):
    for path in lookup_urls():
        assert APIClient().get(path, secure=True).status_code in (401, 403), path


def test_lookups_work_logged_in(synthetic_small, admin_client):
    for path in lookup_urls():
        assert admin_client.get(path, secure=True).status_code == 200, path


def test_election_stats_are_cached_for_a_past_election(synthetic_small, admin_client):
    cache.clear()

    response = admin_client.get(f"/api/0.1/elections/{FEDERAL}/", secure=True)

    assert response.status_code == 200
    assert response.data["stats"]["total"] > 0
    assert cache.get(get_election_stats_cache_key(FEDERAL)) == response.data["stats"]
