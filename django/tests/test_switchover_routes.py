"""
A25: the public-only read views are gone, the kept lookups need a login
(except polling_places/search/, which external API users call), and the
election stats cache still works on Django's local-memory cache.
"""

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from demsausage.app.models import PollingPlaceNoms, PollingPlaces, Stalls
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
    """The five lookups kept for admin only, with parameters that find something."""
    booth = (
        PollingPlaces.objects.filter(election_id=NSW, status="Active")
        .order_by("id")
        .first()
    )
    stall = Stalls.objects.filter(polling_place__isnull=False).order_by("id").first()
    lonlat = f"{booth.geom.x},{booth.geom.y}"
    return [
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


def test_search_by_names_is_public(synthetic_small):
    """
    The request external API users send: a list of names and an election, no
    login. It returns each polling place with its stall, without `source`.
    """
    noms = (
        PollingPlaceNoms.objects.filter(
            polling_place__election_id=NSW,
            polling_place__status="Active",
            deleted=False,
        )
        .select_related("polling_place")
        .order_by("id")
        .first()
    )
    noms.source = "private-source@example.com"
    noms.save()
    with_stall = noms.polling_place
    other = (
        PollingPlaces.objects.filter(election_id=NSW, status="Active")
        .exclude(name=with_stall.name)
        .order_by("id")
        .first()
    )

    # The names are repeated until the URL is far longer than any electorate's.
    names = ",".join([with_stall.name, other.name] * 150)
    response = APIClient().get(
        "/api/0.1/polling_places/search/",
        {"polling_place_names": names, "election_id": NSW},
        secure=True,
    )

    assert response.status_code == 200
    booths = {booth["id"]: booth for booth in response.json()}
    assert {with_stall.id, other.id} <= set(booths)
    assert {booth["name"] for booth in booths.values()} == {
        with_stall.name,
        other.name,
    }
    assert booths[with_stall.id]["stall"]["noms"] == noms.noms
    assert "source" not in booths[with_stall.id]["stall"]
    assert "private-source@example.com" not in response.content.decode()


def test_search_is_read_only(synthetic_small):
    response = APIClient().post(
        "/api/0.1/polling_places/search/", {}, format="json", secure=True
    )
    assert response.status_code in (401, 403, 405)


def test_election_stats_are_cached_for_a_past_election(synthetic_small, admin_client):
    cache.clear()

    response = admin_client.get(f"/api/0.1/elections/{FEDERAL}/", secure=True)

    assert response.status_code == 200
    assert response.data["stats"]["total"] > 0
    assert cache.get(get_election_stats_cache_key(FEDERAL)) == response.data["stats"]
