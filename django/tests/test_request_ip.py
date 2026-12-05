from types import SimpleNamespace

import pytest
from django.test import RequestFactory
from simple_history.models import HistoricalRecords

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
