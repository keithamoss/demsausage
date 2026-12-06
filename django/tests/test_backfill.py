"""A17: the backfill command publishes every public election through a named sink."""

import io
import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from demsausage.app.management.commands.backfill import _changed_paths
from demsausage.app.models import Elections, PollingPlaceNoms, PollingPlaces
from demsausage.app.sausage.publishing import LocalFolderSink, publish_election

pytestmark = pytest.mark.django_db(transaction=True)

# synthetic_small: 1 is the open NSW election (primary), 2 a past federal
# election, 3 a hidden VIC election.
NSW, FEDERAL, HIDDEN = 1, 2, 3
CURRENT = "api/0.1/current_map_image.png"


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
    assert sink.get("api/0.1/map_image/1.png") is not None
    assert sink.get("api/0.1/map_image/2.png") is not None
    assert sink.get("api/0.1/map_image/3.png") is None
    assert sink.get(CURRENT) == sink.get("api/0.1/map_image/1.png")


def test_rerun_skips_but_still_writes_missing_map_images(sink):
    backfill()
    elections_json = sink.get("data/elections.json")
    sink.delete(CURRENT)
    sink.delete("api/0.1/map_image/2.png")

    *records, summary = backfill()

    assert [r["event"] for r in records] == ["publish_skipped", "publish_skipped"]
    assert sink.get("data/elections.json") == elections_json
    assert sink.get(CURRENT) == sink.get("api/0.1/map_image/1.png")
    assert sink.get("api/0.1/map_image/2.png") is not None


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


def diff():
    """Run backfill --diff and return its report, whether or not it fails."""
    out = io.StringIO()
    try:
        call_command("backfill", "--sink", "local", "--diff", "--json", stdout=out)
    except CommandError:
        pass
    return json.loads(out.getvalue())


def test_diff_of_fresh_copies_is_empty(sink):
    # A stall with a source: dropped from the copy, and never in the report.
    PollingPlaceNoms.objects.filter(deleted=False).update(source="someone@example.com")
    backfill()

    out = io.StringIO()
    call_command("backfill", "--sink", "local", "--diff", "--json", stdout=out)

    report = json.loads(out.getvalue())
    assert report["differences"] == []
    # Map, export and stats per election, and the two election lists.
    assert report["files_compared"] == 3 * Elections.objects.count() + 2
    assert "someone@example.com" not in out.getvalue()


def test_diff_reports_changed_missing_and_unexpected_copies(sink):
    backfill()
    booth = PollingPlaces.objects.filter(election_id=NSW).order_by("id").first()
    # .update(): no signal, so nothing republishes.
    PollingPlaces.objects.filter(id=booth.id).update(premises="Synthetic Changed Hall")
    sink.delete("api/0.1/export/2.json")
    sink.put("api/0.1/map/3.json", b"{}", "application/json", "")
    # A deleted election's copy.
    sink.put("api/0.1/elections/99/stats.json", b"{}", "application/json", "")

    with pytest.raises(CommandError, match="5 compat copies differ"):
        call_command("backfill", "--sink", "local", "--diff", stdout=io.StringIO())
    differences = {d["key"]: d for d in diff()["differences"]}

    assert differences["api/0.1/map/1.json"]["paths"] == [
        f"features[id={booth.id}].properties.premises"
    ]
    assert differences["api/0.1/export/1.json"]["paths"] == [
        f"[id={booth.id}].premises"
    ]
    assert differences["api/0.1/export/2.json"]["difference"] == "missing"
    assert differences["api/0.1/map/3.json"]["difference"] == "unexpected"
    assert differences["api/0.1/elections/99/stats.json"]["difference"] == "unexpected"


def test_diff_ignores_test_elections_in_the_public_list(sink):
    backfill()
    Elections.objects.filter(id=HIDDEN).update(is_hidden=False, is_test=True)

    assert diff()["differences"] == []


def test_diff_compares_upcoming_on_the_elections_both_list(sink):
    # The view lists this past hidden election (no lower bound); the copy
    # doesn't. The upcoming view reads the real clock, so dates are from now.
    now = timezone.now()
    Elections.objects.filter(id=HIDDEN).update(election_day=now + timedelta(weeks=4))
    past = Elections.objects.get(id=HIDDEN)
    past.pk = None
    past.name = "Synthetic Past Hidden Election"
    past.short_name = "synthetic_past_hidden"
    past.election_day = now - timedelta(weeks=1)
    Elections.objects.bulk_create([past])
    backfill()

    assert diff()["differences"] == []

    Elections.objects.filter(id=HIDDEN).update(name="Synthetic Renamed Election")

    assert diff()["differences"] == [
        {
            "key": "api/0.1/elections/upcoming.json",
            "difference": "changed",
            "paths_count": 2,
            "paths": [f"[id={HIDDEN}].name", f"[id={HIDDEN}].name_url_safe"],
        }
    ]


def test_diff_expects_no_stats_copy_where_stats_fail(sink):
    with patch(
        "demsausage.app.sausage.sausagelytics.FederalSausagelytics.get_stats",
        side_effect=ZeroDivisionError,
    ):
        backfill()
        assert diff()["differences"] == []


def test_diff_reports_a_stale_upcoming_entry(sink):
    Elections.objects.filter(id=HIDDEN).update(
        election_day=timezone.now() + timedelta(weeks=4)
    )
    backfill()
    # Made a test election without a publish: the copy still lists it.
    Elections.objects.filter(id=HIDDEN).update(is_test=True)

    assert diff()["differences"] == [
        {
            "key": "api/0.1/elections/upcoming.json",
            "difference": "changed",
            "paths_count": 1,
            "paths": [f"[id={HIDDEN}]"],
        }
    ]


def test_changed_paths_tells_booleans_from_numbers():
    assert _changed_paths({"bbq": True}, {"bbq": 1}) == ["bbq"]
