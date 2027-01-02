"""Django and the worker queue a publish of every active election when they start."""

from datetime import timedelta
from unittest.mock import call

import pytest
from django.apps import apps
from django.contrib.gis.geos import Polygon
from django.utils import timezone

from demsausage.app.models import Elections


@pytest.fixture
def delay(mocker):
    return mocker.patch(
        "demsausage.app.sausage.elections.task_regenerate_cached_election_data.delay"
    )


def make_election(name, days_away, **kwargs):
    return Elections.objects.create(
        name=name,
        short_name=name,
        geom=Polygon.from_bbox((110, -45, 160, -9)),
        election_day=timezone.now() + timedelta(days=days_away),
        jurisdiction="NSW",
        **kwargs,
    )


@pytest.mark.django_db
def test_production_start_queues_active_elections_primary_first(monkeypatch, delay):
    monkeypatch.setenv("ENVIRONMENT", "PRODUCTION")
    monkeypatch.delenv("BUILD", raising=False)
    upcoming = make_election("Upcoming", 30)
    primary = make_election("Primary", 60, is_primary=True)
    make_election("Finished", -10)
    make_election("Hidden", 30, is_hidden=True)

    apps.get_app_config("app").ready()

    assert delay.call_args_list == [
        call(election_id=primary.id),
        call(election_id=upcoming.id),
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "env",
    [
        {"ENVIRONMENT": "DEVELOPMENT"},
        {"ENVIRONMENT": "PRODUCTION", "BUILD": "YES"},
    ],
)
def test_development_and_image_builds_queue_nothing(monkeypatch, delay, env):
    monkeypatch.delenv("BUILD", raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    make_election("Upcoming", 30)

    apps.get_app_config("app").ready()

    delay.assert_not_called()
