"""
A16: the stats file in each version folder, and retrying a publish that fails
after the new version is listed.

The stats file is compared byte for byte with the stats view's response (which
needs a login since A25) for the same synthetic data.
"""

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import brotli
import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIClient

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


@pytest.mark.parametrize("election_id", [FEDERAL, HIDDEN])
def test_stats_file_matches_the_stats_view(sink, election_id):
    # HIDDEN, made public, is the state election with stats: the synthetic
    # NSW election has id 1, which the stats view refuses.
    Elections.objects.filter(id=HIDDEN).update(is_hidden=False)
    publish(sink, election_id)

    response = stats_view(election_id)
    assert response.status_code == 200

    folder = f"data/{election_id}/v3-20270116093012/"
    assert brotli.decompress(sink.get(folder + "stats.json")) == response.content

    entry = json.loads(sink.get("data/elections.json"))[0]
    assert entry["files"]["stats"] == "/" + folder + "stats.json"


def test_stats_failure_still_publishes_the_site_files(sink):
    with patch(
        "demsausage.app.sausage.sausagelytics.FederalSausagelytics.get_stats",
        side_effect=ZeroDivisionError,
    ):
        assert publish(sink, FEDERAL) is not None

    entry = json.loads(sink.get("data/elections.json"))[0]
    assert entry["files"]["stats"] is None
    assert sink.get("data/2/v3-20270116093012/points.json") is not None

    # Publishing another election relists this version still without stats.
    publish(sink, NSW)
    entries = {e["id"]: e for e in json.loads(sink.get("data/elections.json"))}
    assert entries[FEDERAL]["version_folder"] == "v3-20270116093012"
    assert entries[FEDERAL]["files"]["stats"] is None


def test_election_without_stats_gets_no_stats_file(sink):
    # The stats view refuses id 1 (production's first election).
    assert stats_view(NSW).status_code == 404
    publish(sink, NSW)

    assert sink.get("data/1/v3-20270116093012/stats.json") is None


OLD_POINTS = "data/2/v3-20270116093012/points.json"


def set_up_a_superseded_version(sink):
    """Publish v3 and v4, then queue v5, two days later, which prunes v3."""
    publish(sink, FEDERAL)
    Elections.objects.filter(id=FEDERAL).update(data_version=4)
    publish_election(FEDERAL, sink=sink, now=NOW + timedelta(days=1))
    Elections.objects.filter(id=FEDERAL).update(data_version=5)
    assert sink.get(OLD_POINTS) is not None
    return NOW + timedelta(days=3)


def test_killed_worker_after_the_flip_is_retried_in_full(sink, tmp_path):
    class Killed(BaseException):
        """Like a kill signal, `except Exception` never sees it."""

    class KilledWhilePruningSink(LocalFolderSink):
        def delete_folder(self, prefix):
            raise Killed

    now = set_up_a_superseded_version(sink)
    with pytest.raises(Killed):
        publish_election(FEDERAL, sink=KilledWhilePruningSink(str(tmp_path)), now=now)
    assert Elections.objects.get(id=FEDERAL).published_version == 5

    assert publish_election(FEDERAL, sink=sink, now=now) is not None
    assert sink.get(OLD_POINTS) is None
    assert Elections.objects.get(id=FEDERAL).last_publish_error == ""


def test_failure_after_the_flip_is_retried_in_full(sink, tmp_path):
    class PruneFailsSink(LocalFolderSink):
        def delete_folder(self, prefix):
            raise OSError("disk full")

    now = set_up_a_superseded_version(sink)
    with pytest.raises(OSError):
        publish_election(FEDERAL, sink=PruneFailsSink(str(tmp_path)), now=now)
    election = Elections.objects.get(id=FEDERAL)
    assert election.published_version == 5
    assert election.last_publish_error == "OSError: disk full"

    # RQ's retry runs without force: the recorded error stops it skipping.
    assert publish_election(FEDERAL, sink=sink, now=now) is not None
    assert sink.get(OLD_POINTS) is None
    assert Elections.objects.get(id=FEDERAL).last_publish_error == ""
