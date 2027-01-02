"""
A11: publishing is queued only after the transaction commits, and each queued
publish bumps the election's data version.

These use real transactions (`transaction=True`), so `on_commit` callbacks run
as they would in production rather than being discarded with the test's
wrapping transaction.
"""

import threading
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from demsausage.app.enums import PollingPlaceStatus, StallStatus
from demsausage.app.models import Elections, PollingPlaces, Stalls
from demsausage.app.sausage.loader import RollbackPollingPlaces
from demsausage.app.sausage.publishing import queue_election_publish
from demsausage.app.views.stall_unofficial_views import ApproveUnofficialStallView
from demsausage.app.views.stall_views import StallsViewSet
from tests.conftest import MINIMAL_ROW, make_csv, run_loader_full

pytestmark = pytest.mark.django_db(transaction=True)

NSW_ELECTION_ID = 1  # synthetic_small: the open NSW election
PENDING_STALL_ID = 10  # synthetic_small: pending, at a booth with no noms yet


@pytest.fixture
def synthetic_small():
    call_command("loaddata", "synthetic_small", verbosity=0)


@pytest.fixture
def delay():
    """The job's `.delay`, recording whether it ran inside a transaction."""
    with patch(
        "demsausage.app.sausage.publishing.task_regenerate_cached_election_data"
    ) as task:
        task.delay.side_effect = lambda **kwargs: task.in_atomic_block.append(
            connection.in_atomic_block
        )
        task.in_atomic_block = []
        yield task


@pytest.fixture(autouse=True)
def no_discord():
    with patch("demsausage.app.signals.send_discord_webhook_message"):
        yield


def test_rolled_back_transaction_queues_nothing(synthetic_small, delay):
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            queue_election_publish(NSW_ELECTION_ID)
            raise RuntimeError("roll back")

    delay.delay.assert_not_called()
    assert Elections.objects.get(id=NSW_ELECTION_ID).data_version == 0


def test_commit_bumps_version_then_queues_the_job(synthetic_small, delay):
    with transaction.atomic():
        queue_election_publish(NSW_ELECTION_ID)
        delay.delay.assert_not_called()

    delay.delay.assert_called_once_with(election_id=NSW_ELECTION_ID)
    assert delay.in_atomic_block == [False]
    election = Elections.objects.get(id=NSW_ELECTION_ID)
    assert election.data_version == 1
    assert election.data_changed_at is not None


def test_changed_at_is_when_the_oldest_unpublished_change_was_made(
    synthetic_small, delay
):
    """Later changes used to restart the lag, so a stuck publisher looked healthy."""
    elections = Elections.objects.filter(id=NSW_ELECTION_ID)
    queue_election_publish(NSW_ELECTION_ID)
    first = elections.get().data_changed_at

    queue_election_publish(NSW_ELECTION_ID)
    assert elections.get().data_changed_at == first

    elections.update(published_version=2)
    queue_election_publish(NSW_ELECTION_ID)
    assert elections.get().data_changed_at > first


def test_redis_failure_does_not_fail_the_saved_change(synthetic_small, delay, caplog):
    delay.delay.side_effect = RedisConnectionError("Redis is down")

    queue_election_publish(NSW_ELECTION_ID)

    assert Elections.objects.get(id=NSW_ELECTION_ID).data_version == 1
    assert "Couldn't queue a publish of election 1" in caplog.text


def test_approve_queues_a_job_that_sees_the_approved_stall(synthetic_small, delay):
    """Regression: the job used to be queued inside approve's transaction."""
    seen = []
    delay.delay.side_effect = lambda **kwargs: seen.append(
        (
            connection.in_atomic_block,
            Stalls.objects.get(id=PENDING_STALL_ID).status,
            Stalls.objects.get(id=PENDING_STALL_ID).polling_place.noms_id,
        )
    )
    request = APIRequestFactory().post(
        "/",
        {"pollingPlaceNoms": {"noms": {"bbq": True}}, "approvalType": "merged by hand"},
        format="json",
    )
    force_authenticate(request, user=User.objects.get())

    with patch("demsausage.app.views.stall_views.send_stall_approved_email"):
        response = StallsViewSet.as_view({"post": "approve"})(
            request, pk=PENDING_STALL_ID
        )

    assert response.status_code == 200
    assert len(seen) == 1
    in_atomic_block, status, noms_id = seen[0]
    assert in_atomic_block is False
    assert status == StallStatus.APPROVED
    assert noms_id is not None


def test_approving_unofficial_stall_queues_one_publish(synthetic_small, delay):
    """Round 121: the new polling place's save queues exactly one publish."""
    Elections.objects.filter(id=NSW_ELECTION_ID).update(
        polling_places_loaded=False, election_day=timezone.now() + timedelta(days=1)
    )
    stall = Stalls.objects.create(
        election_id=NSW_ELECTION_ID,
        name="Synthetic unofficial stall",
        description="Synthetic",
        noms={"bbq": True},
        email="unofficial@example.com",
        submitter_type="owner",
        location_info={
            "name": "Synthetic Hall",
            "address": "1 Synthetic St",
            "state": "NSW",
            "geom": {"type": "Point", "coordinates": [151.2093, -33.8688]},
        },
    )
    booths_before = PollingPlaces.objects.filter(election_id=NSW_ELECTION_ID).count()
    request = APIRequestFactory().post("/", {}, format="json")
    force_authenticate(request, user=User.objects.get())

    with patch("demsausage.app.views.stall_unofficial_views.send_stall_approved_email"):
        response = ApproveUnofficialStallView.as_view()(request, pk=stall.pk)

    assert response.status_code == 200
    assert (
        PollingPlaces.objects.filter(election_id=NSW_ELECTION_ID).count()
        == booths_before + 1
    )
    delay.delay.assert_called_once_with(election_id=NSW_ELECTION_ID)
    assert delay.in_atomic_block == [False]


def test_saving_a_stale_election_keeps_the_publish_state(synthetic_small, delay):
    """Copilot review: the loader saves an election it read before approvals."""
    stale = Elections.objects.get(id=NSW_ELECTION_ID)
    queue_election_publish(NSW_ELECTION_ID)  # an approval commits meanwhile

    stale.polling_places_loaded = False
    stale.save()

    election = Elections.objects.get(id=NSW_ELECTION_ID)
    assert election.polling_places_loaded is False
    # 1 from the approval, plus 1 from the save itself (A14 queues a publish on
    # every election save); the stale 0 was not written back.
    assert election.data_version == 2
    assert election.data_changed_at is not None


def test_removing_a_booths_stall_queues_a_publish(synthetic_small, delay):
    """An admin removes a stall from a booth: the public map must drop it too."""
    booth = PollingPlaces.objects.filter(
        election_id=NSW_ELECTION_ID,
        status=PollingPlaceStatus.ACTIVE,
        noms__deleted=False,
    ).first()
    client = APIClient()
    client.force_authenticate(User.objects.get())

    response = client.delete(
        f"/api/0.1/polling_places/{booth.id}/delete_polling_place_noms/",
        secure=True,
        HTTP_X_FORWARDED_FOR="203.0.113.7",  # nginx always sends it
    )

    assert response.status_code == 200
    booth.noms.refresh_from_db()
    assert booth.noms.deleted is True
    delay.delay.assert_called_with(election_id=NSW_ELECTION_ID)


def test_loading_polling_places_queues_a_publish(test_election, delay):
    run_loader_full(test_election, make_csv([MINIMAL_ROW]))

    assert PollingPlaces.objects.filter(
        election=test_election, status=PollingPlaceStatus.ACTIVE
    ).exists()
    delay.delay.assert_called_with(election_id=test_election.id)


def test_rolling_back_a_polling_place_load_queues_a_publish(test_election, delay):
    run_loader_full(test_election, make_csv([MINIMAL_ROW]))
    run_loader_full(test_election, make_csv([MINIMAL_ROW]))
    delay.delay.reset_mock()

    RollbackPollingPlaces(test_election, dry_run=False).run()

    delay.delay.assert_called_with(election_id=test_election.id)


def test_two_approvals_at_once_send_one_email(synthetic_small, delay):
    """The second approval waits for the first, then is told it's already done."""
    statuses = []

    def approve():
        request = APIRequestFactory().post(
            "/", {"pollingPlaceNoms": {"noms": {"bbq": True}}}, format="json"
        )
        force_authenticate(request, user=User.objects.get())
        response = StallsViewSet.as_view({"post": "approve"})(
            request, pk=PENDING_STALL_ID
        )
        statuses.append(response.status_code)

    def approve_in_thread():
        try:
            approve()
        finally:
            connection.close()

    second = threading.Thread(target=approve_in_thread)

    def start_the_second_approval(*args):
        # The first approval is still uncommitted here. Give the second one
        # time to read the stall, or to wait for it.
        if change_reason.call_count == 1:
            second.start()
            second.join(timeout=1)

    with (
        patch("demsausage.app.views.stall_views.send_stall_approved_email") as email,
        patch("demsausage.app.views.stall_views.update_change_reason") as change_reason,
    ):
        change_reason.side_effect = start_the_second_approval
        approve()
        second.join(timeout=10)

    # Either can finish recording first, once the first has committed.
    assert sorted(statuses) == [200, 418]
    assert email.call_count == 1


def test_django_admin_cannot_edit_the_publish_state(rf):
    """A form opened before a publish would save an old version number back."""
    request = rf.get("/")
    request.user = User(is_staff=True, is_superuser=True)

    fields = admin.site._registry[Elections].get_form(request).base_fields

    assert "name" in fields
    assert not {"data_version", "published_version", "published_at"} & set(fields)
