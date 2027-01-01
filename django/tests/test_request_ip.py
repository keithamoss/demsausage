from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.test import RequestFactory
from django.utils import timezone
from rest_framework.test import APIClient
from simple_history.models import HistoricalRecords

from demsausage.app.models import Stalls
from demsausage.app.sausage.mailgun import make_confirmation_hash
from demsausage.app.sausage.request_ip import get_client_ip
from demsausage.app.signals import pre_create_historical_record_callback

# Synthetic addresses from the documentation ranges (RFC 5737, RFC 3849).
VISITOR = "203.0.113.7"
PROXIES = ["198.51.100.1", "192.0.2.10"]


@pytest.mark.parametrize("hops", [1, 2, 3])
def test_reads_x_real_ip_whatever_the_forwarded_for_hops(hops):
    forwarded_for = ", ".join([VISITOR, *PROXIES][:hops])
    request = RequestFactory().get(
        "/", HTTP_X_FORWARDED_FOR=forwarded_for, HTTP_X_REAL_IP=VISITOR
    )

    assert get_client_ip(request) == VISITOR


def test_ipv6():
    request = RequestFactory().get("/", HTTP_X_REAL_IP="2001:db8::1")

    assert get_client_ip(request) == "2001:db8::1"


def test_missing_header_returns_none():
    assert get_client_ip(RequestFactory().get("/")) is None


def test_ignores_client_supplied_forwarded_for():
    # Without nginx's X-Real-IP we don't trust a header the client could have set.
    request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR=VISITOR)

    assert get_client_ip(request) is None


def test_invalid_value_returns_none():
    request = RequestFactory().get("/", HTTP_X_REAL_IP="not-an-ip")

    assert get_client_ip(request) is None


def test_history_record_without_header_does_not_raise():
    # Regression: a missing X-Forwarded-For used to raise KeyError (500 on stall writes).
    history_instance = SimpleNamespace(ip_address="unset")
    HistoricalRecords.thread.request = RequestFactory().post("/")
    try:
        pre_create_historical_record_callback(
            sender=None, history_instance=history_instance
        )
    finally:
        del HistoricalRecords.thread.request

    assert history_instance.ip_address is None


@pytest.mark.django_db
def test_submitting_and_editing_a_stall_records_each_visitors_ip(test_election):
    test_election.is_hidden = False
    test_election.election_day = timezone.now() + timedelta(days=5)
    test_election.save()

    def client(visitor):
        # Three hops in X-Forwarded-For used to fail the save.
        return APIClient(
            HTTP_X_REAL_IP=visitor,
            HTTP_X_FORWARDED_FOR=", ".join([visitor, *PROXIES]),
        )

    with (
        patch("demsausage.app.signals.send_discord_webhook_message"),
        patch("demsausage.app.views.stall_views.send_stall_submitted_email"),
        patch("demsausage.app.views.stall_views.send_stall_edited_email"),
        patch("demsausage.rq.jobs.task_regenerate_cached_election_data.delay"),
    ):
        submitted = client("203.0.113.7").post(
            "/api/0.1/stalls/",
            {
                "election": test_election.id,
                "submitter_type": "owner",
                "name": "Test stall",
                "description": "Test",
                "noms": {"bbq": True},
                "email": "test@example.com",
                "location_info": {
                    "name": "Test Hall",
                    "address": "1 Test St",
                    "state": "NSW",
                    "geom": {"type": "Point", "coordinates": [151.2093, -33.8688]},
                },
            },
            format="json",
            secure=True,
        )
        assert submitted.status_code == 201, submitted.content

        stall = Stalls.objects.get()
        token = "test-token"
        edited = client("203.0.113.8").patch(
            f"/api/0.1/stalls/{stall.id}/update_and_resubmit/",
            {
                "token": token,
                "signature": make_confirmation_hash(stall.id, token),
                "description": "Edited",
            },
            format="json",
            secure=True,
        )
        assert edited.status_code == 200, edited.content

    history = Stalls.history.order_by("history_id").values_list(
        "history_type", "ip_address"
    )
    assert list(history) == [("+", "203.0.113.7"), ("~", "203.0.113.8")]
