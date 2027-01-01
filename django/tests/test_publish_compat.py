"""
A16: the /api/0.1 compatibility copies and the stats file.

Each copy is compared byte for byte with the old view's response for the
same synthetic data, after applying the differences documented in
`build_compat_copies()`. A25 removed the public views; their responses are
rebuilt by backfill's removed_*_view() helpers, and the stats view now needs
a login.
"""

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import brotli
import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone as django_timezone
from rest_framework.renderers import JSONRenderer
from rest_framework.test import APIClient

from demsausage.app.management.commands.backfill import (
    removed_elections_public_view,
    removed_elections_upcoming_view,
    removed_map_view,
)
from demsausage.app.models import Elections
from demsausage.app.sausage.publishing import LocalFolderSink, publish_election

pytestmark = pytest.mark.django_db(transaction=True)

# synthetic_small: 1 is the open NSW election, 2 a past federal election, 3 a
# hidden VIC election.
NSW, FEDERAL, HIDDEN = 1, 2, 3
NOW = datetime(2027, 1, 16, 9, 30, 12, tzinfo=timezone.utc)


@pytest.fixture
def sink(tmp_path):
    call_command("loaddata", "synthetic_small", verbosity=0)
    return LocalFolderSink(str(tmp_path))


def publish(sink, election_id, now=NOW):
    Elections.objects.filter(id=election_id).update(data_version=3)
    return publish_election(election_id, sink=sink, now=now)


def stats_view(election_id: int):
    """Return the stats view's response to a logged-in GET."""
    client = APIClient()
    client.force_authenticate(User.objects.create(username="stats-reader"))
    return client.get(f"/api/0.1/elections/{election_id}/stats/", secure=True)


def render(data) -> bytes:
    return JSONRenderer().render(data)


@pytest.mark.parametrize("election_id", [NSW, FEDERAL])
def test_map_copy_matches_the_old_view(sink, election_id):
    publish(sink, election_id)

    expected = removed_map_view(election_id)
    expected["features"].sort(key=lambda feature: feature["id"])

    assert sink.get(f"api/0.1/map/{election_id}.json") == render(expected)


def test_elections_public_copy_leaves_out_test_elections(sink):
    Elections.objects.filter(id=HIDDEN).update(is_hidden=False, is_test=True)
    publish(sink, NSW)

    expected = [e for e in removed_elections_public_view() if not e["is_test"]]

    assert [e["id"] for e in expected] == [NSW, FEDERAL]
    assert sink.get("api/0.1/elections/public.json") == render(expected)


def test_elections_upcoming_copy_has_a_lower_date_bound(sink):
    # The view's 12-week window was from the real clock, so publish "now".
    now = django_timezone.now()
    Elections.objects.filter(id=HIDDEN).update(election_day=now + timedelta(weeks=4))
    past = Elections.objects.get(id=HIDDEN)
    past.pk = None
    past.name = "Synthetic Past Hidden Election"
    past.short_name = "synthetic_past_hidden"
    past.election_day = now - timedelta(weeks=1)
    Elections.objects.bulk_create([past])
    publish(sink, NSW, now=now)

    upcoming = removed_elections_upcoming_view(now)
    expected = [e for e in upcoming if e["id"] == HIDDEN]

    assert len(upcoming) == 2
    assert sink.get("api/0.1/elections/upcoming.json") == render(expected)


@pytest.mark.parametrize("election_id", [FEDERAL, HIDDEN])
def test_stats_copy_and_stats_file_match_the_stats_view(sink, election_id):
    # HIDDEN, made public, is the state election with stats: the synthetic
    # NSW election has id 1, which the stats view refuses.
    Elections.objects.filter(id=HIDDEN).update(is_hidden=False)
    publish(sink, election_id)

    response = stats_view(election_id)
    assert response.status_code == 200

    copy = sink.get(f"api/0.1/elections/{election_id}/stats.json")
    assert copy == response.content
    folder = f"data/{election_id}/v3-20270116093012/"
    assert brotli.decompress(sink.get(folder + "stats.json")) == response.content

    entry = json.loads(sink.get("data/elections.json"))[0]
    assert entry["files"]["stats"] == "/" + folder + "stats.json"


def test_stats_failure_still_publishes_the_site_files(sink):
    # An earlier version's stats copy, which mustn't outlive it.
    sink.put("api/0.1/elections/2/stats.json", b"{}", "application/json", "")
    with patch(
        "demsausage.app.sausage.sausagelytics.FederalSausagelytics.get_stats",
        side_effect=ZeroDivisionError,
    ):
        assert publish(sink, FEDERAL) is not None

    entry = json.loads(sink.get("data/elections.json"))[0]
    assert entry["files"]["stats"] is None
    assert sink.get("data/2/v3-20270116093012/points.json") is not None
    assert sink.get("api/0.1/elections/2/stats.json") is None

    # Publishing another election relists this version still without stats.
    publish(sink, NSW)
    entries = {e["id"]: e for e in json.loads(sink.get("data/elections.json"))}
    assert entries[FEDERAL]["version_folder"] == "v3-20270116093012"
    assert entries[FEDERAL]["files"]["stats"] is None


def test_election_without_stats_gets_no_stats_files(sink):
    # The stats view refuses id 1 (production's first election): no copy.
    assert stats_view(NSW).status_code == 404
    publish(sink, NSW)

    assert sink.list("api/0.1/elections/1/") == []
    assert sink.get("data/1/v3-20270116093012/stats.json") is None


def test_hiding_an_election_drops_it_from_the_election_copies(sink):
    publish(sink, NSW)
    Elections.objects.filter(id=NSW).update(data_version=4, is_hidden=True)
    publish_election(NSW, sink=sink, now=NOW)

    public = json.loads(sink.get("api/0.1/elections/public.json"))
    assert [e["id"] for e in public] == [FEDERAL]
    assert sink.get("api/0.1/map/1.json") is None


def test_killed_worker_after_the_flip_is_retried_in_full(sink, tmp_path):
    class Killed(BaseException):
        """Like a kill signal, `except Exception` never sees it."""

    class KilledDuringCompatSink(LocalFolderSink):
        def put(self, key, *args, **kwargs):
            if key.startswith("api/0.1/map/"):
                raise Killed
            super().put(key, *args, **kwargs)

    with pytest.raises(Killed):
        publish(KilledDuringCompatSink(str(tmp_path)), FEDERAL)
    assert Elections.objects.get(id=FEDERAL).published_version == 3

    later = NOW + timedelta(minutes=1)
    assert publish_election(FEDERAL, sink=sink, now=later) is not None
    assert sink.get("api/0.1/map/2.json") is not None
    assert Elections.objects.get(id=FEDERAL).last_publish_error == ""


def test_failure_after_the_flip_is_retried_in_full(sink, tmp_path):
    class CompatFailsSink(LocalFolderSink):
        def put(self, key, *args, **kwargs):
            # The JSON copies only: A24's map images are also under api/ but
            # are written before the flip.
            if key.startswith("api/") and key.endswith(".json"):
                raise OSError("disk full")
            super().put(key, *args, **kwargs)

    with pytest.raises(OSError):
        publish(CompatFailsSink(str(tmp_path)), FEDERAL)
    election = Elections.objects.get(id=FEDERAL)
    assert election.published_version == 3
    assert election.last_publish_error == "OSError: disk full"

    # RQ's retry runs without force: the recorded error stops it skipping.
    later = NOW + timedelta(minutes=1)
    assert publish_election(FEDERAL, sink=sink, now=later) is not None
    assert sink.get("api/0.1/map/2.json") is not None
    assert Elections.objects.get(id=FEDERAL).last_publish_error == ""
