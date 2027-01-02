"""
A15: a change to anything the points or card files publish queues a publish,
not just a change to `noms`, so a booth's card can't go stale.

Real transactions (`transaction=True`), so `on_commit` callbacks run.
"""

from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIRequestFactory, force_authenticate

from demsausage.app.enums import StallStatus
from demsausage.app.models import PollingPlaces, Stalls
from demsausage.app.views.stall_views import StallsViewSet

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def synthetic_small():
    call_command("loaddata", "synthetic_small", verbosity=0)


@pytest.fixture
def delay():
    with patch(
        "demsausage.app.sausage.publishing.task_regenerate_cached_election_data"
    ) as task:
        yield task.delay


@pytest.fixture(autouse=True)
def no_discord_or_email():
    with (
        patch("demsausage.app.signals.send_discord_webhook_message"),
        patch("demsausage.app.views.stall_views.send_stall_approved_email"),
    ):
        yield


def test_description_only_approval_queues_a_publish(synthetic_small, delay):
    """Regression: an approval that leaves noms alone used to queue nothing."""
    stall = Stalls.objects.filter(
        status=StallStatus.PENDING, polling_place__noms__isnull=False
    ).first()
    noms = stall.polling_place.noms
    request = APIRequestFactory().post(
        "/",
        {
            "pollingPlaceNoms": {
                "noms": noms.noms,
                "description": noms.description + " Now with gluten-free rolls.",
            },
            "approvalType": "merged by hand",
        },
        format="json",
    )
    force_authenticate(request, user=User.objects.get())

    response = StallsViewSet.as_view({"post": "approve"})(request, pk=stall.id)

    assert response.status_code == 200
    delay.assert_called_with(election_id=stall.election_id)


def test_booth_text_change_queues_a_publish(synthetic_small, delay):
    booth = PollingPlaces.objects.filter(status="Active").first()
    booth.entrance_desc = "Enter from the side gate."
    booth.save()

    delay.assert_called_once_with(election_id=booth.election_id)


def test_unpublished_booth_field_change_queues_nothing(synthetic_small, delay):
    booth = PollingPlaces.objects.filter(status="Active").first()
    booth.internal_notes = "Synthetic note for admins only."
    booth.save()

    delay.assert_not_called()


def test_moving_or_deleting_a_stall_queues_a_publish(synthetic_small, delay):
    stall = Stalls.objects.filter(polling_place__isnull=False).first()
    other = (
        PollingPlaces.objects.filter(election_id=stall.election_id, status="Active")
        .exclude(id=stall.polling_place_id)
        .first()
    )

    stall.polling_place = other
    stall.save()
    delay.assert_called_with(election_id=stall.election_id)

    delay.reset_mock()
    stall.delete()
    delay.assert_called_once_with(election_id=stall.election_id)


def test_moving_a_stall_to_another_election_queues_both(synthetic_small, delay):
    stall = Stalls.objects.filter(polling_place__isnull=False).first()
    old_election_id = stall.election_id
    other = (
        PollingPlaces.objects.filter(status="Active")
        .exclude(election_id=old_election_id)
        .first()
    )

    stall.election_id = other.election_id
    stall.polling_place = other
    stall.save()

    queued = {call.kwargs["election_id"] for call in delay.call_args_list}
    assert queued == {old_election_id, other.election_id}


def test_the_booths_election_is_published_not_the_stalls(synthetic_small, delay):
    """An admin can link a stall to a booth in another election."""
    stall = Stalls.objects.filter(
        status=StallStatus.PENDING, polling_place__isnull=False
    ).first()
    other = (
        PollingPlaces.objects.filter(status="Active")
        .exclude(election_id=stall.election_id)
        .first()
    )

    stall.polling_place = other
    stall.save()
    delay.assert_any_call(election_id=other.election_id)

    delay.reset_mock()
    stall.status = StallStatus.APPROVED
    stall.save()
    delay.assert_called_once_with(election_id=other.election_id)

    delay.reset_mock()
    stall.delete()
    delay.assert_called_once_with(election_id=other.election_id)


def test_stats_field_change_queues_a_publish(synthetic_small, delay):
    booth = PollingPlaces.objects.filter(status="Active").first()
    booth.extras = {"OrdVoteEst": 1234}
    booth.save()

    delay.assert_called_once_with(election_id=booth.election_id)
