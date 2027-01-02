"""
A15: the points file and card files in each version folder, and pruning.

The golden files in `shared/test-vectors/published/` are what publishing the
small synthetic fixture's NSW and federal elections gives (round 124); part
B's tests load the same files (round 127). Only the federal one has a stats
file (A16): the synthetic NSW election has id 1, which the stats view
refuses (production's first election). After an intended change to the
files, rewrite them with:

    UPDATE_PUBLISHED_GOLDEN_FILES=1 python -m pytest tests/test_publish_points_cards.py
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import brotli
import pytest
from django.core.management import call_command

from demsausage.app.models import (
    Elections,
    PollingPlaceNoms,
    PollingPlaces,
    Stalls,
)
from demsausage.app.sausage.publishing import (
    CACHE_IMMUTABLE,
    CARD_FILE_SIZE,
    LocalFolderSink,
    publish_election,
)

pytestmark = pytest.mark.django_db(transaction=True)

NSW = 1  # The open NSW election in synthetic_small; the federal fixture's is 1 too.
FEDERAL = 2  # The past federal election in synthetic_small.
NOW = datetime(2027, 1, 16, 9, 30, 12, tzinfo=timezone.utc)
FOLDER = "data/1/v3-20270116093012/"

GOLDEN_DIR = Path(__file__).parents[2] / "shared" / "test-vectors" / "published"

CARD_FIELDS = {
    "name",
    "premises",
    "state",
    "geom",
    "address",
    "divisions",
    "entrance_desc",
    "booth_info",
    "wheelchair_access",
    "wheelchair_access_description",
    "chance_of_sausage",
    "has_approved_subs",
    "stall",
}
STALL_FIELDS = {"noms", "name", "description", "opening_hours", "website"}


@pytest.fixture
def sink(tmp_path):
    return LocalFolderSink(str(tmp_path))


def publish(fixture: str, sink: LocalFolderSink, now: datetime = NOW) -> dict:
    """Load a synthetic fixture and publish its election 1 as version 3."""
    call_command("loaddata", fixture, verbosity=0)
    Elections.objects.filter(id=NSW).update(data_version=3)
    return publish_election(NSW, sink=sink, now=now)


def read_file(sink: LocalFolderSink, key: str) -> bytes:
    """Return a published file's JSON bytes, decompressing the brotli ones."""
    body = sink.get(key)
    # Version folders hold the brotli files (round 125).
    return brotli.decompress(body) if re.match(r"data/\d+/v", key) else body


def published_files(sink: LocalFolderSink) -> dict[str, dict]:
    """Return the points, stalls and card files of version 3, parsed."""
    return {
        key[len(FOLDER) :]: json.loads(read_file(sink, key))
        for key in sink.list(FOLDER)
    }


def test_published_files_match_the_golden_files(sink):
    publish("synthetic_small", sink)
    Elections.objects.filter(id=FEDERAL).update(data_version=3)
    publish_election(FEDERAL, sink=sink, now=NOW)
    keys = sink.list("data/")

    if os.environ.get("UPDATE_PUBLISHED_GOLDEN_FILES"):
        for key in keys:
            path = GOLDEN_DIR / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(read_file(sink, key))

    golden = sorted(
        str(path.relative_to(GOLDEN_DIR))
        for path in GOLDEN_DIR.rglob("*.json")
        if path.is_file()
    )
    assert keys == golden
    for key in keys:
        assert read_file(sink, key) == (GOLDEN_DIR / key).read_bytes(), key


@pytest.mark.parametrize(
    "fixture",
    ["synthetic_small", pytest.param("synthetic_federal", marks=pytest.mark.slow)],
)
def test_every_booth_is_in_exactly_one_card_file(sink, fixture):
    record = publish(fixture, sink)
    # A15 acceptance: a federal publish takes about 6 s or less on staging.
    print(f"\n{fixture}: {record['booths']} booths in {record['total']} s")

    files = published_files(sink)
    points = files.pop("points.json")
    del files["stalls.json"]
    booth_ids = list(
        PollingPlaces.objects.filter(election_id=NSW, status="Active")
        .order_by("id")
        .values_list("id", flat=True)
    )
    assert [feature["id"] for feature in points["features"]] == booth_ids

    # Every booth's card is in the file its `cf` names, and nowhere else.
    card_ids = [int(booth_id) for cards in files.values() for booth_id in cards]
    assert sorted(card_ids) == booth_ids
    for feature in points["features"]:
        assert str(feature["id"]) in files[f"cards/{feature['properties']['cf']}.json"]

    # About 100 booths per file: all full but the last.
    sizes = [len(files[f"cards/{i}.json"]) for i in range(len(files))]
    assert all(size == CARD_FILE_SIZE for size in sizes[:-1])
    assert 0 < sizes[-1] <= CARD_FILE_SIZE

    # Sensible stored sizes: brotli-11 card files are a few KB, and a federal
    # points file is about 165 KB (doc 15 §4.1).
    stored = {key: len(sink.get(key)) for key in sink.list(FOLDER)}
    assert max(size for key, size in stored.items() if "/cards/" in key) < 20_000
    assert stored[FOLDER + "points.json"] < 250_000


def test_files_carry_only_the_fields_the_site_reads(sink):
    publish("synthetic_small", sink)
    files = published_files(sink)
    points = files.pop("points.json")
    del files["stalls.json"]

    for feature in points["features"]:
        assert set(feature["properties"]) == {
            "noms",
            "name",
            "premises",
            "state",
            "ec_id",
            "cf",
        }
        # Round 127: coordinates rounded to 6 decimal places.
        for value in feature["geometry"]["coordinates"]:
            assert round(value, 6) == value

    stalls = 0
    for cards in files.values():
        for card in cards.values():
            assert set(card) == CARD_FIELDS
            if card["stall"] is not None:
                # Never stall.source (round 54), extras or other unread fields.
                assert set(card["stall"]) == STALL_FIELDS
                stalls += 1
    assert stalls > 0


def test_deleted_stall_is_not_published(sink):
    call_command("loaddata", "synthetic_small", verbosity=0)
    booth = PollingPlaces.objects.filter(election_id=NSW).exclude(noms=None).first()
    PollingPlaceNoms.objects.filter(id=booth.noms_id).update(deleted=True)
    Elections.objects.filter(id=NSW).update(data_version=3)

    publish_election(NSW, sink=sink, now=NOW)

    files = published_files(sink)
    feature = next(f for f in files["points.json"]["features"] if f["id"] == booth.id)
    assert feature["properties"]["noms"] is None
    card = files[f"cards/{feature['properties']['cf']}.json"][str(booth.id)]
    assert card["stall"] is None


def test_stall_links_lead_to_the_stalls_booth(sink):
    """
    Emails link to a stall by id. The link has to work while an owner's edit
    waits for review, and after a load gives the booth a new id and name.
    """
    call_command("loaddata", "synthetic_small", verbosity=0)
    stalls = Stalls.objects.filter(election_id=NSW).exclude(polling_place=None)
    stall, never_approved = stalls.filter(status="Pending").order_by("id")[:2]
    Stalls.history.filter(id__in=[stall.id, never_approved.id]).delete()

    stall.status = "Approved"
    stall.save()
    stall.status = "Pending"  # The owner edits it.
    stall.save()
    new_booth = (
        PollingPlaces.objects.filter(election_id=NSW, status="Active")
        .exclude(id=stall.polling_place_id)
        .last()
    )
    # The loader repoints stalls with update().
    Stalls.objects.filter(id=stall.id).update(polling_place=new_booth)
    Elections.objects.filter(id=NSW).update(data_version=3)

    publish_election(NSW, sink=sink, now=NOW)

    booths = published_files(sink)["stalls.json"]
    assert booths[str(stall.id)] == new_booth.id
    assert str(never_approved.id) not in booths


def make_version(sink: LocalFolderSink, name: str) -> None:
    """Put a stand-in version folder in the sink."""
    sink.put(f"data/1/{name}/points.json", b"{}", "", CACHE_IMMUTABLE)
    sink.put(f"data/1/{name}/cards/0.json", b"{}", "", CACHE_IMMUTABLE)


def hours_ago(hours: int) -> datetime:
    return NOW - timedelta(hours=hours)


def stamp(hours: int) -> str:
    """Return the folder timestamp of `hours` before NOW."""
    return hours_ago(hours).strftime("%Y%m%d%H%M%S")


def publish_after(sink: LocalFolderSink, previous_hours: int) -> None:
    """Publish version 3, the previously listed version being `previous_hours` old."""
    call_command("loaddata", "synthetic_small", verbosity=0)
    Elections.objects.filter(id=NSW).update(
        data_version=3, published_version=2, published_at=hours_ago(previous_hours)
    )
    publish_election(NSW, sink=sink, now=NOW)


def test_versions_superseded_over_24_hours_ago_are_pruned(sink):
    # v0 was replaced 25 hours ago: it goes.
    make_version(sink, f"v0-{stamp(72)}")
    # v1 is 25 hours old but was current until 23 hours ago: it stays a day
    # longer for the tabs still on it.
    make_version(sink, f"v1-{stamp(25)}")
    # v2 was current until this publish.
    make_version(sink, f"v2-{stamp(23)}")

    publish_after(sink, previous_hours=23)

    assert sink.list_folders("data/1/") == [
        f"v1-{stamp(25)}",
        f"v2-{stamp(23)}",
        "v3-20270116093012",
    ]


def test_folder_from_a_failed_publish_is_not_taken_for_a_successor(sink):
    # v1 was listed for 3 days; a publish 30 hours ago failed before the
    # flip, leaving a folder that was never listed.
    make_version(sink, f"v1-{stamp(72)}")
    make_version(sink, f"v2-{stamp(30)}")

    publish_after(sink, previous_hours=72)

    # v1 was replaced only now, so it stays a day; the unlisted folder goes.
    assert sink.list_folders("data/1/") == [f"v1-{stamp(72)}", "v3-20270116093012"]


def test_pruning_failure_keeps_the_publish_recorded(tmp_path):
    class PruneFailsSink(LocalFolderSink):
        calls = 0

        def list_folders(self, prefix):
            # The unlisted-folder cleanup before the upload works; pruning
            # after the flip fails.
            self.calls += 1
            if self.calls > 1:
                raise OSError("list failed")
            return super().list_folders(prefix)

    sink = PruneFailsSink(str(tmp_path))
    make_version(sink, f"v1-{stamp(72)}")
    make_version(sink, f"v2-{stamp(30)}")  # From a failed publish.

    with pytest.raises(OSError):
        publish_after(sink, previous_hours=72)

    # elections.json already lists v3, so the columns that the next
    # elections.json is built from must say so too.
    election = Elections.objects.get(id=NSW)
    assert (election.published_version, election.published_at) == (3, NOW)
    # The unlisted folder went before the flip, so the next publish can't take
    # it for v1's successor.
    assert LocalFolderSink(str(tmp_path)).list_folders("data/1/") == [
        f"v1-{stamp(72)}",
        "v3-20270116093012",
    ]


def test_folder_listed_in_elections_json_is_kept_when_postgres_is_stale(sink):
    # A run 30 hours ago wrote elections.json naming v2, then died before
    # recording it, so Postgres still says v1.
    make_version(sink, f"v1-{stamp(72)}")
    make_version(sink, f"v2-{stamp(30)}")
    sink.put(
        "data/elections.json",
        json.dumps([{"id": NSW, "version_folder": f"v2-{stamp(30)}"}]).encode(),
        "application/json",
        CACHE_IMMUTABLE,
    )

    publish_after(sink, previous_hours=72)

    # v2 was listed, so it stays; v1 was replaced by it 30 hours ago.
    assert sink.list_folders("data/1/") == [f"v2-{stamp(30)}", "v3-20270116093012"]


def test_elections_json_beats_a_newer_restored_published_at(sink):
    # After a staging refresh, Postgres says 25 hours ago, but the bucket's
    # elections.json lists v1 (72 hours); v2 (30 hours) was never listed.
    make_version(sink, f"v1-{stamp(72)}")
    make_version(sink, f"v2-{stamp(30)}")
    sink.put(
        "data/elections.json",
        json.dumps([{"id": NSW, "version_folder": f"v1-{stamp(72)}"}]).encode(),
        "application/json",
        CACHE_IMMUTABLE,
    )

    publish_after(sink, previous_hours=25)

    # v1 was replaced only now, so it stays a day; v2 goes.
    assert sink.list_folders("data/1/") == [f"v1-{stamp(72)}", "v3-20270116093012"]


def publish_version(sink: LocalFolderSink, version: int, listed: tuple[int, int]):
    """Publish `version` at NOW; Postgres lists version listed[0], listed[1] hours old."""
    call_command("loaddata", "synthetic_small", verbosity=0)
    Elections.objects.filter(id=NSW).update(
        data_version=version,
        published_version=listed[0],
        published_at=hours_ago(listed[1]),
    )
    publish_election(NSW, sink=sink, now=NOW)


def test_same_second_unlisted_folder_is_deleted(sink):
    # v1 was listed; a publish in the same second failed, leaving v2.
    make_version(sink, f"v1-{stamp(30)}")
    make_version(sink, f"v2-{stamp(30)}")

    publish_version(sink, 3, listed=(1, 30))

    assert sink.list_folders("data/1/") == [f"v1-{stamp(30)}", "v3-20270116093012"]


def test_same_second_versions_are_ordered_by_number(sink):
    # v9 and v10 were both published in one second; v10 was current until now.
    make_version(sink, f"v9-{stamp(72)}")
    make_version(sink, f"v10-{stamp(72)}")

    publish_version(sink, 11, listed=(10, 72))

    assert sink.list_folders("data/1/") == [
        f"v10-{stamp(72)}",
        "v11-20270116093012",
    ]
