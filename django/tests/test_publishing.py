"""
A14: publish_election(), the sinks, elections.json and the upcoming file.

These use real transactions (`transaction=True`) so the publish's REPEATABLE
READ transaction runs as it does in the worker, and the local sink writes to a
temporary folder.
"""

import io
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import boto3
import pytest
from botocore.stub import Stubber
from django.contrib.auth.models import User
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from demsausage.app.models import Elections
from demsausage.app.sausage import publish_keys
from demsausage.app.sausage.publishing import (
    CACHE_IMMUTABLE,
    CACHE_SHORT,
    LocalFolderSink,
    S3Sink,
    publish_election,
    version_folder,
)
from demsausage.app.views.election_views import ElectionsViewSet
from demsausage.rq.jobs import (
    task_force_publish_election,
    task_regenerate_cached_election_data,
)

pytestmark = pytest.mark.django_db(transaction=True)

# synthetic_small: 1 is the open NSW election (primary), 2 a past federal
# election, 3 a hidden VIC election in November 2027.
NSW, FEDERAL, HIDDEN = 1, 2, 3
NOW = datetime(2027, 1, 16, 9, 30, 12, 500000, tzinfo=timezone.utc)


@pytest.fixture
def synthetic_small():
    call_command("loaddata", "synthetic_small", verbosity=0)


@pytest.fixture
def sink(tmp_path):
    return LocalFolderSink(str(tmp_path))


def set_versions(election_id, data_version, **fields):
    Elections.objects.filter(id=election_id).update(data_version=data_version, **fields)


def read_json(sink, key):
    return json.loads(sink.get(key))


def test_version_folder_name():
    assert (
        version_folder(58, 143, datetime(2027, 1, 16, 9, 30, 12, tzinfo=timezone.utc))
        == "data/58/v143-20270116093012/"
    )


def test_publish_writes_elections_json_and_upcoming(synthetic_small, sink):
    set_versions(NSW, 3)

    record = publish_election(NSW, sink=sink, now=NOW)

    assert read_json(sink, "data/elections.json") == [
        {
            "id": NSW,
            "name": "Synthetic NSW Election 2027",
            "name_url_safe": "synthetic_nsw_election_2027",
            "short_name": "synthetic_nsw_2027",
            "geom": json.loads(Elections.objects.get(id=NSW).geom.geojson),
            "is_primary": True,
            "is_federal": False,
            "is_state": True,
            "polling_day": "2027-03-27",
            "polling_places_loaded": True,
            "jurisdiction": "nsw",
            "published_version": 3,
            "published_at": "2027-01-16T09:30:12Z",
            "version_folder": "v3-20270116093012",
            "files": {
                "points": "/data/1/v3-20270116093012/points.json",
                "cards": "/data/1/v3-20270116093012/cards/",
                # The stats view refuses id 1 (production's first election).
                "stats": None,
            },
            "map_image_url": "/api/0.1/map_image/1/",
        }
    ]
    assert read_json(sink, "data/upcoming_elections.json") == [
        {
            "id": HIDDEN,
            "name": "Synthetic Hidden Election 2027",
            "polling_day": "2027-11-27",
            "jurisdiction": "vic",
        }
    ]

    election = Elections.objects.get(id=NSW)
    assert election.published_version == 3
    assert election.published_at == NOW.replace(microsecond=0)
    assert election.last_publish_error == ""
    assert record["version"] == 3
    # The points file, 3 card files for 300 booths, the map image's fallback
    # card and current copy (NSW is primary), the two lists, and the map
    # and two election list compat copies.
    assert record["booths"] == 300
    assert record["files_written"] == 11
    assert set(record["timings"]) == {
        "query",
        "build",
        "upload",
        "flip",
        "compat",
        "prune",
    }


def test_elections_json_lists_other_published_elections_in_id_order(
    synthetic_small, sink
):
    set_versions(NSW, 3)
    set_versions(FEDERAL, 7)
    publish_election(FEDERAL, sink=sink, now=NOW)

    publish_election(NSW, sink=sink, now=datetime(2027, 1, 17, tzinfo=timezone.utc))

    entries = read_json(sink, "data/elections.json")
    assert [(e["id"], e["version_folder"]) for e in entries] == [
        (NSW, "v3-20270117000000"),
        (FEDERAL, "v7-20270116093012"),
    ]


def test_unlisted_folder_advertises_stats_only_if_its_file_exists(
    synthetic_small, sink
):
    set_versions(NSW, 3)
    set_versions(FEDERAL, 7)
    publish_election(FEDERAL, sink=sink, now=NOW)
    stats_key = "data/2/v7-20270116093012/stats.json"
    assert sink.get(stats_key) is not None

    # As after a staging refresh: the manifest no longer lists the folder.
    sink.put("data/elections.json", b"[]", "application/json", CACHE_SHORT)
    publish_election(NSW, sink=sink, now=datetime(2027, 1, 17, tzinfo=timezone.utc))
    federal = read_json(sink, "data/elections.json")[1]
    assert federal["files"]["stats"] == "/" + stats_key

    sink.delete(stats_key)
    sink.put("data/elections.json", b"[]", "application/json", CACHE_SHORT)
    set_versions(NSW, 4)
    publish_election(NSW, sink=sink, now=datetime(2027, 1, 18, tzinfo=timezone.utc))
    federal = read_json(sink, "data/elections.json")[1]
    assert federal["files"]["stats"] is None


def test_output_is_deterministic(synthetic_small, sink, tmp_path):
    set_versions(NSW, 3)
    publish_election(NSW, sink=sink, now=NOW)
    first = sink.get("data/elections.json")

    other = LocalFolderSink(str(tmp_path / "other"))
    publish_election(NSW, force=True, sink=other, now=NOW)

    assert other.get("data/elections.json") == first
    assert first == json.dumps(
        json.loads(first), sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def test_up_to_date_election_is_skipped_unless_forced(synthetic_small, sink):
    set_versions(NSW, 3)
    publish_election(NSW, sink=sink, now=NOW)
    sink.delete("data/elections.json")

    assert publish_election(NSW, sink=sink, now=NOW) is None
    assert sink.get("data/elections.json") is None

    assert publish_election(NSW, force=True, sink=sink, now=NOW) is not None
    assert sink.get("data/elections.json") is not None


def test_change_committed_during_a_publish_is_left_for_the_next_job(
    synthetic_small, tmp_path
):
    class ChangeDuringPublishSink(LocalFolderSink):
        def put(self, key, *args, **kwargs):
            # Another request commits a change while the job is uploading.
            set_versions(NSW, 4)
            super().put(key, *args, **kwargs)

    an_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    set_versions(NSW, 3, data_changed_at=an_hour_ago)
    publish_election(NSW, sink=ChangeDuringPublishSink(str(tmp_path)), now=NOW)

    election = Elections.objects.get(id=NSW)
    assert (election.published_version, election.data_version) == (3, 4)
    # The change from an hour ago is published, so the lag starts again.
    assert election.data_changed_at > an_hour_ago


def test_hidden_and_test_elections_are_left_out(synthetic_small, sink):
    set_versions(FEDERAL, 2, published_at=NOW, published_version=1, is_test=True)
    set_versions(NSW, 3)

    publish_election(NSW, sink=sink, now=NOW)

    assert [e["id"] for e in read_json(sink, "data/elections.json")] == [NSW]


def test_hiding_an_election_deletes_its_files(synthetic_small, sink):
    set_versions(NSW, 3)
    publish_election(NSW, sink=sink, now=NOW)
    election_keys = [
        "data/1/v3-20270116093012/points.json",
        "api/0.1/map/1.json",
        "api/0.1/elections/1/stats.json",
        "api/0.1/map_image/1.png",
        "api/0.1/current_map_image.png",  # NSW is the primary election.
    ]
    for key in election_keys + ["data/2/v1-20270101000000/points.json"]:
        sink.put(key, b"{}", "application/json", CACHE_SHORT)

    set_versions(NSW, 4, is_hidden=True)
    publish_election(NSW, sink=sink, now=NOW)

    assert read_json(sink, "data/elections.json") == []
    assert all(sink.get(key) is None for key in election_keys)
    assert sink.list("data/") == [
        "data/2/v1-20270101000000/points.json",
        "data/elections.json",
        "data/upcoming_elections.json",
    ]
    assert Elections.objects.get(id=NSW).published_at is None


def test_every_put_sets_its_file_class_headers(synthetic_small, tmp_path):
    puts = []

    class RecordingSink(LocalFolderSink):
        def put(self, key, body, content_type, cache_control, content_encoding=None):
            puts.append((key, content_type, cache_control, content_encoding))
            super().put(key, body, content_type, cache_control, content_encoding)

    set_versions(NSW, 3)
    publish_election(NSW, sink=RecordingSink(str(tmp_path)), now=NOW)

    # The version folder first, as brotli with the immutable class (round
    # 125), then the map images (A24), then the lists (round 128), then the
    # uncompressed compat copies.
    folder = "data/1/v3-20270116093012/"
    assert puts == [
        (folder + "points.json", "application/json", CACHE_IMMUTABLE, "br"),
        (folder + "cards/0.json", "application/json", CACHE_IMMUTABLE, "br"),
        (folder + "cards/1.json", "application/json", CACHE_IMMUTABLE, "br"),
        (folder + "cards/2.json", "application/json", CACHE_IMMUTABLE, "br"),
        ("api/0.1/map_image/1.png", "image/png", CACHE_SHORT, None),
        ("api/0.1/current_map_image.png", "image/png", CACHE_SHORT, None),
        ("data/upcoming_elections.json", "application/json", CACHE_SHORT, None),
        ("data/elections.json", "application/json", CACHE_SHORT, None),
        ("api/0.1/map/1.json", "application/json", CACHE_SHORT, None),
        ("api/0.1/elections/public.json", "application/json", CACHE_SHORT, None),
        ("api/0.1/elections/upcoming.json", "application/json", CACHE_SHORT, None),
    ]


def test_lists_refresh_in_seconds_and_version_files_keep_for_a_year(
    synthetic_small, tmp_path
):
    """Too long on the lists, and an approved stall wouldn't show for everyone."""
    cache_control = {}

    class RecordingSink(LocalFolderSink):
        def put(self, key, body, content_type, cache, content_encoding=None):
            cache_control[key] = cache

    set_versions(NSW, 3)
    publish_election(NSW, sink=RecordingSink(str(tmp_path)), now=NOW)

    assert "max-age=5," in cache_control["data/elections.json"]
    points = cache_control["data/1/v3-20270116093012/points.json"]
    assert "max-age=31536000" in points and "immutable" in points


def test_storage_error_is_recorded_and_raised(synthetic_small, tmp_path):
    class FailingSink(LocalFolderSink):
        def put(self, *args, **kwargs):
            raise OSError("disk full")

    set_versions(NSW, 3, published_version=2)

    with (
        pytest.raises(OSError),
        patch("demsausage.app.sausage.publishing.logger") as logger,
    ):
        publish_election(NSW, sink=FailingSink(str(tmp_path)), now=NOW)

    failed = json.loads(logger.error.call_args.args[0])
    assert failed["event"] == "publish_failed"
    assert failed["error"] == "OSError: disk full"
    assert set(failed["timings"]) == {"query", "build"}

    election = Elections.objects.get(id=NSW)
    assert election.last_publish_error == "OSError: disk full"
    assert election.published_version == 2

    publish_election(NSW, sink=LocalFolderSink(str(tmp_path)), now=NOW)
    assert Elections.objects.get(id=NSW).last_publish_error == ""


def test_unknown_sink_setting_is_recorded_as_an_error(synthetic_small, settings):
    settings.PUBLISH_SINK = "s4"
    set_versions(NSW, 3)

    with pytest.raises(ImproperlyConfigured):
        publish_election(NSW, now=NOW)

    election = Elections.objects.get(id=NSW)
    assert election.published_version == 0
    assert (
        election.last_publish_error == "ImproperlyConfigured: Unknown PUBLISH_SINK 's4'"
    )


def test_s3_sink_sends_headers_lists_folders_and_treats_missing_keys_as_none():
    client = boto3.client(
        "s3",
        region_name="ap-southeast-2",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    # Don't let the sink look for real credentials.
    with patch("demsausage.app.sausage.publishing.boto3.client", return_value=client):
        sink = S3Sink("data-bucket")

    with Stubber(sink.client) as stubber:
        stubber.add_response(
            "put_object",
            {},
            {
                "Bucket": "data-bucket",
                "Key": "data/1/v3-20270116093012/points.json",
                "Body": b"x",
                "ContentType": "application/json",
                "CacheControl": "public, max-age=31536000, immutable",
                "ContentEncoding": "br",
            },
        )
        stubber.add_client_error("get_object", "NoSuchKey", http_status_code=404)
        stubber.add_response(
            "get_object",
            {"Body": io.BytesIO(b"[]")},
            {"Bucket": "data-bucket", "Key": "data/elections.json"},
        )
        stubber.add_response(
            "list_objects_v2",
            {
                "CommonPrefixes": [
                    {"Prefix": "data/1/v3-20270116093012/"},
                    {"Prefix": "data/1/v2-20270115000000/"},
                ]
            },
            {"Bucket": "data-bucket", "Prefix": "data/1/", "Delimiter": "/"},
        )

        sink.put(
            "data/1/v3-20270116093012/points.json",
            b"x",
            "application/json",
            "public, max-age=31536000, immutable",
            content_encoding="br",
        )
        assert sink.get("data/missing.json") is None
        assert sink.get("data/elections.json") == b"[]"
        assert sink.list_folders("data/1/") == [
            "v2-20270115000000",
            "v3-20270116093012",
        ]


def test_s3_sink_deletes_a_folder_in_batches():
    with patch("demsausage.app.sausage.publishing.boto3.client") as client:
        sink = S3Sink("data-bucket")
    keys = [f"data/1/v3-20270116093012/cards/{i:04}.json" for i in range(1001)]
    client().get_paginator().paginate.return_value = [
        {"Contents": [{"Key": key} for key in keys]}
    ]
    client().delete_objects.return_value = {}

    sink.delete_folder("data/1/v3-20270116093012/")

    batches = [
        [item["Key"] for item in call.kwargs["Delete"]["Objects"]]
        for call in client().delete_objects.call_args_list
    ]
    assert [len(batch) for batch in batches] == [1000, 1]
    assert sum(batches, []) == keys

    client().delete_objects.return_value = {"Errors": [{"Key": keys[0]}]}
    with pytest.raises(OSError):
        sink.delete_folder("data/1/v3-20270116093012/")


# The job, the signal and the republish controls


@pytest.fixture
def no_job_logging():
    with patch("demsausage.rq.jobs.log_task_debug_info"):
        yield


def test_job_publishes_when_publish_to_sink_is_on(settings, no_job_logging):
    settings.PUBLISH_TO_SINK = True

    with patch("demsausage.app.sausage.publishing.publish_election") as publish:
        task_regenerate_cached_election_data(election_id=NSW, force=True)

    publish.assert_called_once_with(NSW, force=True)


def test_job_writes_memcached_when_publish_to_sink_is_off(
    settings, synthetic_small, no_job_logging
):
    settings.PUBLISH_TO_SINK = False

    with (
        patch("demsausage.app.sausage.publishing.publish_election") as publish,
        patch("demsausage.rq.jobs.cache") as cache,
        patch("demsausage.app.webdriver.get_map_screenshot", return_value=b"png"),
    ):
        task_regenerate_cached_election_data(election_id=NSW)

    publish.assert_not_called()
    assert [c.args[0] for c in cache.set.call_args_list] == [
        "election_1_polling_places_geojson",
        "election_1_polling_places_json",
        "election_/api/0.1/map_image/1/_map_export_png",
        "current_election_map_export_png",
    ]


@pytest.fixture
def queued_task():
    with patch(
        "demsausage.app.sausage.publishing.task_regenerate_cached_election_data"
    ) as task:
        yield task


def test_saving_an_election_queues_a_publish(synthetic_small, queued_task):
    election = Elections.objects.get(id=NSW)
    election.name = "Renamed"
    election.save()

    assert Elections.objects.get(id=NSW).data_version == 1
    queued_task.delay.assert_called_once_with(election_id=NSW)


def test_republish_action_queues_a_publish(synthetic_small, queued_task):
    request = APIRequestFactory().post(f"/api/0.1/elections/{NSW}/republish/")
    force_authenticate(request, user=User.objects.first())

    response = ElectionsViewSet.as_view({"post": "republish"})(request, pk=NSW)

    assert response.status_code == 200
    assert Elections.objects.get(id=NSW).data_version == 1
    queued_task.delay.assert_called_once_with(election_id=NSW)


def test_republish_action_needs_a_login(synthetic_small, queued_task):
    response = APIClient().post(f"/api/0.1/elections/{NSW}/republish/", secure=True)

    assert response.status_code == 403
    queued_task.delay.assert_not_called()


def test_republish_all_queues_current_elections_first(synthetic_small):
    out = io.StringIO()
    with patch(
        "demsausage.app.management.commands.republish_all.task_force_publish_election"
    ) as task:
        call_command("republish_all", "--force", "--json", stdout=out)

    # The primary first, then newest polling day first.
    assert json.loads(out.getvalue()) == {
        "queued": [NSW, HIDDEN, FEDERAL],
        "force": True,
    }
    assert [c.kwargs for c in task.delay.call_args_list] == [
        {"election_id": NSW},
        {"election_id": HIDDEN},
        {"election_id": FEDERAL},
    ]


def test_forced_publish_is_not_absorbed_by_a_waiting_publish():
    """Regression: --force was dropped when a normal publish was already queued."""
    waiting = {"task_regenerate_cached_election_data_1"}
    with (
        patch(
            "demsausage.rq.custom_classes.is_job_queued",
            side_effect=lambda name: name in waiting,
        ),
        patch("rq.queue.Queue.enqueue_call") as enqueue,
    ):
        task_regenerate_cached_election_data.delay(election_id=1)
        task_force_publish_election.delay(election_id=1)

    names = [c.kwargs["meta"]["_custom_job_name"] for c in enqueue.call_args_list]
    assert names == ["task_force_publish_election_1"]


# publish_status


def test_publish_status(synthetic_small):
    changed_at = datetime(2027, 1, 16, 9, 0, 0, tzinfo=timezone.utc)
    set_versions(NSW, 5, published_version=4, data_changed_at=changed_at)
    set_versions(
        FEDERAL,
        2,
        published_version=2,
        data_changed_at=changed_at,
        published_at=changed_at,
        last_publish_error="OSError: disk full",
    )

    out = io.StringIO()
    with patch("django.utils.timezone.now", return_value=NOW):
        call_command("publish_status", "--json", stdout=out)

    rows = {row["id"]: row for row in json.loads(out.getvalue())}
    assert set(rows) == {NSW, FEDERAL}  # The hidden election is left out.
    assert rows[NSW]["lag_seconds"] == 1812
    assert rows[FEDERAL]["lag_seconds"] is None
    assert rows[FEDERAL]["last_publish_error"] == "OSError: disk full"
    assert rows[FEDERAL]["published_at"] == "2027-01-16T09:00:00+00:00"


def test_publish_status_text(synthetic_small):
    set_versions(NSW, 1, last_publish_error="OSError: disk full")

    out = io.StringIO()
    call_command("publish_status", stdout=out)

    assert "1 Synthetic NSW Election 2027: data v1, published v0" in out.getvalue()
    assert "error: OSError: disk full" in out.getvalue()


# The key module


def test_publish_keys_json_is_up_to_date():
    with open(publish_keys.PUBLISH_KEYS_JSON_PATH) as f:
        assert f.read() == publish_keys.compat_routes_json(), (
            "infra/cloudfront-function/publish_keys.json is out of date: run "
            "python django/demsausage/app/sausage/publish_keys.py"
        )
