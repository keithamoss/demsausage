"""A17: the backfill command publishes every public election through a named sink."""

import io
import json
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from demsausage.app.models import Elections
from demsausage.app.sausage.publishing import LocalFolderSink, publish_election

pytestmark = pytest.mark.django_db(transaction=True)

# synthetic_small: 1 is the open NSW election (primary), 2 a past federal
# election, 3 a hidden VIC election.
NSW, FEDERAL, HIDDEN = 1, 2, 3


@pytest.fixture
def sink(tmp_path, settings):
    call_command("loaddata", "synthetic_small", verbosity=0)
    Elections.objects.update(data_version=1)
    settings.PUBLISH_SINK = "local"
    settings.PUBLISH_LOCAL_FOLDER = str(tmp_path)
    return LocalFolderSink(str(tmp_path))


def backfill(*args):
    """Run the backfill with --json and return its parsed output lines."""
    out = io.StringIO()
    call_command("backfill", "--sink", "local", "--json", *args, stdout=out)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_backfill_publishes_public_elections_current_first(sink):
    *records, summary = backfill()

    assert [(r["event"], r["election_id"]) for r in records] == [
        ("publish", NSW),
        ("publish", FEDERAL),
    ]
    assert [e["election_id"] for e in summary["elections"]] == [NSW, FEDERAL]
    assert all(e["total"] >= 0 for e in summary["elections"])
    assert summary["failed"] == []
    assert summary["total"] >= 0

    assert sink.get("data/elections.json") is not None


def test_rerun_skips_up_to_date_elections(sink):
    backfill()
    elections_json = sink.get("data/elections.json")

    *records, summary = backfill()

    assert [r["event"] for r in records] == ["publish_skipped", "publish_skipped"]
    assert sink.get("data/elections.json") == elections_json


def test_forced_backfill_queues_every_public_elections_map_image(sink):
    """The switchover relies on this: no election is left without an image."""
    backfill()

    with patch(
        "demsausage.app.sausage.publishing.task_generate_election_map_screenshot"
    ) as task:
        backfill("--force")

    queued = [call.kwargs["election_id"] for call in task.delay.call_args_list]
    assert queued == [NSW, FEDERAL]


def test_force_republishes_up_to_date_elections(sink):
    backfill()

    *records, _ = backfill("--force")

    assert [r["event"] for r in records] == ["publish", "publish"]


def test_failed_election_is_listed_and_the_rest_carry_on(sink):
    def fail_nsw(election_id, **kwargs):
        if election_id == NSW:
            raise RuntimeError("storage is down")
        return publish_election(election_id, **kwargs)

    out = io.StringIO()
    with patch(
        "demsausage.app.management.commands.backfill.publish_election",
        side_effect=fail_nsw,
    ):
        with pytest.raises(CommandError, match="elections 1"):
            call_command("backfill", "--sink", "local", "--json", stdout=out)

    *records, summary = [json.loads(line) for line in out.getvalue().splitlines()]
    assert records[0] == {
        "event": "publish_failed",
        "election_id": NSW,
        "error": "RuntimeError: storage is down",
        "total": records[0]["total"],
    }
    assert records[1]["event"] == "publish"
    assert summary["failed"] == [NSW]


def test_sink_other_than_publish_sink_is_refused(sink, settings):
    settings.PUBLISH_SINK = "s3"

    with pytest.raises(CommandError, match="PUBLISH_SINK"):
        backfill()

    assert Elections.objects.get(id=NSW).published_at is None
