"""`polling_places/search/`: who can search which election, and how much. Synthetic data only."""

from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.contrib.gis.geos import Point
from rest_framework.test import APIClient

from demsausage.app.enums import PollingPlaceStatus
from demsausage.app.filters import NamePremisesOrAddressFilter
from demsausage.app.models import PollingPlaceFacilityType, PollingPlaces

URL = "/api/0.1/polling_places/search/"


@pytest.fixture(autouse=True)
def no_side_effects(settings):
    """Saving elections and polling places queues real jobs and clears the shared cache."""
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
    }
    with patch("demsausage.rq.custom_classes.CustomQueue.enqueue_call"):
        yield


@pytest.fixture
def polling_places(test_election):
    """Five active polling places, each with a type of place, in a public election."""
    test_election.is_hidden = False
    test_election.is_test = False
    test_election.save()
    facility_type = PollingPlaceFacilityType.objects.create(name="Synthetic School")
    return [
        PollingPlaces.objects.create(
            election=test_election,
            name=f"Synthetic Hall {i}",
            premises="Synthetic Premises",
            address=f"{i} Test St, Testville NSW 2000",
            state="NSW",
            wheelchair_access="Full",
            geom=Point(151.2, -33.8, srid=4326),
            status=PollingPlaceStatus.ACTIVE,
            facility_type=facility_type,
        )
        for i in range(5)
    ]


@pytest.fixture
def admin_client():
    client = APIClient()
    client.force_authenticate(user=User.objects.create_user(username="admin"))
    return client


def search(client, election, **params):
    return client.get(URL, {"election_id": election.id, **params}, secure=True)


def by_name(polling_place):
    return {"polling_place_names": polling_place.name}


@pytest.mark.parametrize("field", ["is_hidden", "is_test"])
def test_non_public_election_is_only_searchable_by_admins(
    field, test_election, polling_places, admin_client
):
    setattr(test_election, field, True)
    test_election.save()
    params = by_name(polling_places[0])

    response = search(APIClient(), test_election, **params)

    assert (response.status_code, response.data) == (200, [])
    assert len(search(admin_client, test_election, **params).data) == 1


def test_public_election_is_searchable_by_name(test_election, polling_places):
    response = search(APIClient(), test_election, **by_name(polling_places[0]))

    assert [p["id"] for p in response.data] == [polling_places[0].id]
    assert response.data[0]["facility_type"] == "Synthetic School"


@pytest.mark.parametrize(
    "params",
    [{"ids": 1}, {"search_term": "Synthetic"}, {"polling_place_names": ""}, {}],
)
def test_logged_out_search_needs_names(params, test_election, polling_places):
    assert search(APIClient(), test_election, **params).status_code == 400


def test_admins_can_search_every_way(test_election, polling_places, admin_client):
    place = polling_places[0]
    for params in (by_name(place), {"ids": place.id}, {"search_term": place.name}):
        response = search(admin_client, test_election, **params)
        assert [p["id"] for p in response.data] == [place.id], params


def test_number_of_search_terms_is_limited(test_election, polling_places, admin_client):
    limit = NamePremisesOrAddressFilter.MAX_SEARCH_TERMS

    at_limit = search(
        admin_client, test_election, search_term=",".join(["Test"] * limit)
    )
    over = search(
        admin_client, test_election, search_term=",".join(["Test"] * (limit + 1))
    )

    assert (at_limit.status_code, len(at_limit.data)) == (200, 5)
    assert over.status_code == 400


def test_lists_of_names_or_ids_have_no_term_limit(
    test_election, polling_places, admin_client
):
    # Well over the limit on search terms, with the one that matches last.
    others = [str(value) for value in range(900_000, 900_100)]
    names = ",".join([*others, polling_places[0].name])
    ids = ",".join([*others, str(polling_places[0].id)])

    by_name = search(APIClient(), test_election, polling_place_names=names)
    by_id = search(admin_client, test_election, ids=ids)

    for response in (by_name, by_id):
        assert response.status_code == 200
        assert [p["id"] for p in response.data] == [polling_places[0].id]


def test_results_do_not_each_need_their_own_query(
    test_election, polling_places, django_assert_num_queries
):
    names = ",".join(p.name for p in polling_places)
    with django_assert_num_queries(1):
        response = search(APIClient(), test_election, polling_place_names=names)

    assert len(response.data) == 5
