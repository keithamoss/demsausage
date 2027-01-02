"""
A21: an empty database migrates, the committed synthetic fixtures load into
it, and they hold no real-looking personal data.

These run `manage.py` against a throwaway database, as CI and a new developer
would, because the test database is built without migrations.
"""

import gzip
import ipaddress
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg2
import pytest
from django.conf import settings
from django.core.management import CommandError, call_command

DJANGO_DIR = Path(__file__).resolve().parents[1]
FIXTURES_DIR = DJANGO_DIR / "demsausage" / "app" / "fixtures"
RESERVED_NETWORKS = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("2001:db8::/32"),
]


def _admin_connection():
    """An autocommit connection to the server's `postgres` database."""
    db = settings.DATABASES["default"]
    connection = psycopg2.connect(
        dbname="postgres",
        user=db["USER"],
        password=db["PASSWORD"],
        host=db["HOST"],
        port=db["PORT"],
    )
    connection.autocommit = True
    return connection


@pytest.fixture
def fresh_database():
    """Create an empty PostGIS database, yield its name, then drop it."""
    name = f"test_fresh_{uuid.uuid4().hex[:12]}"
    admin = _admin_connection()
    with admin.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE "{name}"')

    db = settings.DATABASES["default"]
    with psycopg2.connect(
        dbname=name,
        user=db["USER"],
        password=db["PASSWORD"],
        host=db["HOST"],
        port=db["PORT"],
    ) as connection:
        connection.autocommit = True
        with connection.cursor() as cursor:
            cursor.execute("CREATE EXTENSION postgis")
    connection.close()

    yield name

    with admin.cursor() as cursor:
        cursor.execute(f'DROP DATABASE "{name}"')
    admin.close()


def manage(database: str, *args: str) -> str:
    """Run `manage.py <args>` against `database`; return stdout, failing on error."""
    result = subprocess.run(
        [sys.executable, "manage.py", *args],
        cwd=DJANGO_DIR,
        env={**os.environ, "DB_NAME": database},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr[-3000:]
    return result.stdout


def load_fixture(name: str) -> list[dict]:
    """Read a committed fixture file as a list of serialised rows."""
    path = FIXTURES_DIR / name
    opener = gzip.open if name.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def test_empty_database_migrates_and_loads_small_fixture(fresh_database):
    manage(fresh_database, "migrate", "--noinput")
    manage(fresh_database, "loaddata", "synthetic_small")


def test_small_fixture_matches_the_generator(fresh_database):
    """The committed small fixture is exactly what `--small --seed 1` makes."""
    manage(fresh_database, "migrate", "--noinput")
    manage(fresh_database, "generate_synthetic_data", "--small", "--seed", "1")
    dumped = manage(fresh_database, "dumpdata", "app", "auth.user")

    assert json.loads(dumped) == load_fixture("synthetic_small.json")


@pytest.mark.parametrize(
    "fixture",
    ["synthetic_small", pytest.param("synthetic_federal", marks=pytest.mark.slow)],
)
def test_publish_state_migration_marks_existing_elections_once(fresh_database, fixture):
    """A12, round 158: rows that exist when 0062 runs get data_version 1."""
    manage(fresh_database, "migrate", "--noinput")
    manage(fresh_database, "loaddata", fixture)
    manage(fresh_database, "migrate", "app", "0061", "--noinput")
    manage(fresh_database, "migrate", "--noinput")

    versions = manage(
        fresh_database,
        "shell",
        "-c",
        "from demsausage.app.models import Elections; "
        "print(set(Elections.objects.values_list('data_version', flat=True)))",
    )

    assert versions.strip() == "{1}"


def test_previous_release_can_still_create_elections(fresh_database):
    """
    Rolling the switchover back puts the previous release on this database. It
    doesn't know the publish-state columns, so its inserts leave them out.
    """
    manage(fresh_database, "migrate", "--noinput")

    created = manage(
        fresh_database,
        "shell",
        "-c",
        "from django.db import connection\n"
        "from demsausage.app.models import Elections, ELECTION_PUBLISH_STATE_FIELDS\n"
        "columns = [f.column for f in Elections._meta.local_fields if "
        "f.name not in ELECTION_PUBLISH_STATE_FIELDS]\n"
        "election = Elections(name='Synthetic', short_name='synthetic', "
        "geom='POLYGON((0 0, 1 0, 1 1, 0 0))', election_day='2027-03-27T00:00Z')\n"
        "values = [f.get_db_prep_save(f.pre_save(election, True), connection) "
        "for f in Elections._meta.local_fields "
        "if f.name not in ELECTION_PUBLISH_STATE_FIELDS and not f.primary_key]\n"
        "columns.remove('id')\n"
        "cursor = connection.cursor()\n"
        "cursor.execute('INSERT INTO app_elections (' + ', '.join(columns) + "
        "') VALUES (' + ', '.join(['%s'] * len(columns)) + ')', values)\n"
        "print(Elections.objects.get().name)",
    )

    assert created.strip() == "Synthetic"


@pytest.mark.slow
def test_federal_fixture_loads(fresh_database):
    manage(fresh_database, "migrate", "--noinput")
    manage(fresh_database, "loaddata", "synthetic_federal")


@pytest.mark.parametrize(
    "fixture", ["synthetic_small.json", "synthetic_federal.json.gz"]
)
def test_fixtures_use_only_reserved_emails_and_ips(fixture):
    """Round 139: synthetic data only, so no address could be a real person's."""
    for row in load_fixture(fixture):
        fields = row["fields"]
        for key in ("email", "contact_email"):
            if fields.get(key):
                assert fields[key].endswith("@example.com"), fields[key]
        if fields.get("ip_address"):
            ip = ipaddress.ip_address(fields["ip_address"])
            assert any(ip in network for network in RESERVED_NETWORKS), ip


def test_generator_refuses_to_run_in_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "PRODUCTION")

    with pytest.raises(CommandError, match="production"):
        call_command("generate_synthetic_data", "--small")


@pytest.mark.parametrize(
    "fixture", ["synthetic_small.json", "synthetic_federal.json.gz"]
)
def test_fixture_booths_are_unique_within_each_election(fixture):
    """The public lookup finds a booth by name, premises and state, and 404s on two."""
    booths = [
        (f["election"], f["name"], f["premises"], f["state"])
        for f in (r["fields"] for r in load_fixture(fixture))
        if "premises" in f and "election" in f
    ]

    assert booths and len(booths) == len(set(booths))


def test_federal_fixture_noms_match_federal_2025():
    """Doc 15 §4.4: 1,494 of 3,628 stalls have one noms key; 2,698 have bbq."""
    noms = [
        r["fields"]["noms"]
        for r in load_fixture("synthetic_federal.json.gz")
        if r["model"] == "app.pollingplacenoms"
    ]

    assert sum(len(n) == 1 for n in noms) / len(noms) == pytest.approx(
        1494 / 3628, abs=0.02
    )
    assert sum("bbq" in n for n in noms) / len(noms) == pytest.approx(
        2698 / 3628, abs=0.02
    )


@pytest.mark.parametrize(
    "model, field, documented_p99",
    [
        ("app.pollingplacenoms", "description", 603),
        ("app.pollingplacenoms", "free_text", 214),
        ("app.pollingplacenoms", "name", 74),
        ("app.pollingplacenoms", "opening_hours", 38),
        ("app.pollingplaces", "entrance_desc", 191),
        ("app.pollingplaces", "booth_info", 187),
    ],
)
def test_federal_fixture_text_lengths_match_federal_2025(model, field, documented_p99):
    """Doc 15 §4.4: card text sizes follow Federal 2025 (p99 of non-empty values)."""
    rows = [
        r["fields"]
        for r in load_fixture("synthetic_federal.json.gz")
        if r["model"] == model
    ]
    values = [
        r["noms"].get("free_text") if field == "free_text" else r[field] for r in rows
    ]
    lengths = sorted(len(v) for v in values if v)

    p99 = lengths[int(len(lengths) * 0.99)]
    assert p99 == pytest.approx(documented_p99, rel=0.1)


@pytest.mark.parametrize(
    "fixture", ["synthetic_small.json", "synthetic_federal.json.gz"]
)
def test_fixture_noms_pass_the_serializer_rules(fixture):
    """Admins must be able to edit every synthetic booth's noms and stalls."""
    from demsausage.app.serializers import PollingPlaceNomsSerializer

    serializer = PollingPlaceNomsSerializer()
    for row in load_fixture(fixture):
        if row["model"] in ("app.pollingplacenoms", "app.stalls"):
            serializer._check_noms_validity({"noms": row["fields"]["noms"]})


def _check_stalls_pass_the_view_serializers(fixture: str):
    """
    Load `fixture` and validate each stall with the serializers the public
    create view and update_and_resubmit use for its submitter type, and check
    run-out and red-cross reports were made on polling day, as create requires.
    """
    from django.utils.dateparse import parse_datetime

    from demsausage.app.enums import StallSubmitterType
    from demsausage.app.models import Stalls
    from demsausage.app.sausage.elections import get_stall_state, is_it_election_day
    from demsausage.app.serializers import (
        StallsOwnerSubmissionSerializer,
        StallsOwnerUserEditSerializer,
        StallsTipOffSubmissionSerializer,
        StallsTipOffUserEditSerializer,
    )

    call_command("loaddata", fixture, verbosity=0)

    for row in load_fixture(fixture):
        if row["model"] != "app.stalls":
            continue
        data = {k: v for k, v in row["fields"].items() if v is not None}
        is_owner = data["submitter_type"] == StallSubmitterType.OWNER

        create = (
            StallsOwnerSubmissionSerializer
            if is_owner
            else StallsTipOffSubmissionSerializer
        )(data=data)
        assert create.is_valid(), (row["pk"], create.errors)

        if data["submitter_type"] in (
            StallSubmitterType.TIPOFF_RUN_OUT,
            StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME,
        ):
            # Their public forms only offer "Other", with a required explanation.
            assert data["tipoff_source"] == "other", row["pk"]
            assert data["tipoff_source_other"], row["pk"]

            # Polling day where the booth is (its state, or the unofficial location's).
            stall = Stalls.objects.select_related("election", "polling_place").get(
                pk=row["pk"]
            )
            state = get_stall_state(stall.polling_place, stall.location_info)
            reported = parse_datetime(data["reported_timestamp"])
            assert is_it_election_day(stall.election, state, reported), row["pk"]

        # Run-out and red-cross tip-offs can't be edited at all.
        if is_owner or data["submitter_type"] == StallSubmitterType.TIPOFF:
            edit = (
                StallsOwnerUserEditSerializer
                if is_owner
                else StallsTipOffUserEditSerializer
            )(Stalls.objects.get(pk=row["pk"]), data, partial=True)
            assert edit.is_valid(), (row["pk"], edit.errors)


def test_small_fixture_stalls_pass_the_view_serializers(db):
    _check_stalls_pass_the_view_serializers("synthetic_small.json")


@pytest.mark.slow
def test_federal_fixture_stalls_pass_the_view_serializers(db):
    _check_stalls_pass_the_view_serializers("synthetic_federal.json.gz")


@pytest.mark.parametrize(
    "fixture", ["synthetic_small.json", "synthetic_federal.json.gz"]
)
def test_fixture_booths_are_inside_their_election(fixture):
    """The public address search is bounded by the election's geometry."""
    from django.contrib.gis.geos import GEOSGeometry

    rows = load_fixture(fixture)
    elections = {
        r["pk"]: GEOSGeometry(r["fields"]["geom"])
        for r in rows
        if r["model"] == "app.elections"
    }
    for r in rows:
        f = r["fields"]
        if r["model"] == "app.pollingplaces" and f["state"] != "Overseas":
            assert elections[f["election"]].covers(GEOSGeometry(f["geom"])), r["pk"]


@pytest.mark.parametrize(
    "fixture", ["synthetic_small.json", "synthetic_federal.json.gz"]
)
def test_fixture_noms_history_has_a_known_change_reason(fixture):
    """Booth history and election stats read the reason; none may be unknown."""
    from demsausage.app.enums import PollingPlaceNomsChangeReason

    known = {r.value for r in PollingPlaceNomsChangeReason} - {
        PollingPlaceNomsChangeReason.UNKNOWN.value
    }
    for r in load_fixture(fixture):
        if r["model"] == "app.historicalpollingplacenoms":
            assert r["fields"]["history_change_reason"] in known, r["pk"]
