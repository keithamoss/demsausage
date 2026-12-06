"""Stall ULIDs (A8): generation, uniqueness, links in emails, and the backfill migration."""

import importlib
import random
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.loader import MigrationLoader
from django.utils import timezone as django_timezone
from rest_framework.test import APIRequestFactory

from demsausage.app.models import Stalls
from demsausage.app.sausage import mailgun
from demsausage.app.sausage.mailgun import make_confirmation_hash
from demsausage.app.sausage.ulids import (
    encode_ulid,
    is_ulid,
    new_ulid,
    ulid_as_int,
)
from demsausage.app.views.mail_management_views import MailManagementViewSet
from demsausage.app.views.stall_views import StallsViewSet

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_stall(election, **fields) -> Stalls:
    """Create a synthetic owner stall, with the Discord ping patched out."""
    values = {
        "election": election,
        "name": "Example stall",
        "description": "Sausages",
        "noms": {"bbq": True},
        "email": "owner@example.com",
        "submitter_type": "owner",
        "location_info": {
            "name": "Example Hall",
            "address": "1 Example St",
            "state": "NSW",
            "geom": {"type": "Point", "coordinates": [151.2, -33.8]},
        },
        **fields,
    }
    with patch("demsausage.app.signals.send_discord_webhook_message"):
        return Stalls.objects.create(**values)


def ulid_milliseconds(ulid: str) -> int:
    """The timestamp part of a ULID, in milliseconds since the epoch."""
    return ulid_as_int(ulid) >> 80


@pytest.fixture
def open_election(test_election):
    """The test election, visible and with polling day still to come."""
    test_election.is_hidden = False
    test_election.election_day = django_timezone.now() + timedelta(days=7)
    test_election.save()
    return test_election


# ---------------------------------------------------------------------------
# The generator
# ---------------------------------------------------------------------------


def test_new_ulid_holds_the_given_time_and_sorts_by_it():
    earlier = datetime(2027, 3, 1, 9, 0, tzinfo=timezone.utc)
    later = earlier + timedelta(milliseconds=1)

    ulid = new_ulid(earlier)

    assert is_ulid(ulid)
    assert ulid_milliseconds(ulid) == int(earlier.timestamp() * 1000)
    assert new_ulid(earlier) < new_ulid(later)


def test_encode_and_decode_round_trip():
    for value in (0, 1, 2**80, 2**128 - 1, random.getrandbits(128)):
        assert ulid_as_int(encode_ulid(value)) == value

    assert encode_ulid(2**128 - 1) == "7ZZZZZZZZZZZZZZZZZZZZZZZZZ"
    with pytest.raises(ValueError):
        encode_ulid(2**128)


@pytest.mark.parametrize(
    "value",
    ["123", "", None, 123, "01jf8z3q4m5n6p7r8s9t0v1w2x", "01JF8Z3Q4M5N6P7R8S9T0V1W2I"],
)
def test_is_ulid_rejects_ids_and_junk(value):
    # Numeric ids from old links, lower case, and letters outside Crockford base32.
    assert is_ulid(value) is False


def test_is_ulid_rejects_a_trailing_newline():
    assert is_ulid("01JF8Z3Q4M5N6P7R8S9T0V1W2X\n") is False


# ---------------------------------------------------------------------------
# The column
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_new_stalls_get_distinct_ulids_on_create(test_election):
    before = new_ulid()

    stalls = [make_stall(test_election) for _ in range(20)]

    ulids = [stall.ulid for stall in stalls]
    assert all(is_ulid(ulid) for ulid in ulids)
    assert len(set(ulids)) == len(ulids)
    # Generated now, so the time part is no earlier than just before the creates.
    assert all(ulid[:10] >= before[:10] for ulid in ulids)


@pytest.mark.django_db
def test_ulids_are_unique_in_the_database(test_election):
    first = make_stall(test_election)

    with pytest.raises(IntegrityError), transaction.atomic():
        make_stall(test_election, ulid=first.ulid)


@pytest.mark.django_db
def test_history_rows_carry_the_stall_ulid(test_election):
    stall = make_stall(test_election)
    stall.name = "Renamed stall"
    with patch("demsausage.app.signals.send_discord_webhook_message"):
        stall.save()

    assert {row.ulid for row in stall.history.all()} == {stall.ulid}


# ---------------------------------------------------------------------------
# Links in emails
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_submitted_email_edit_link_uses_the_ulid(test_election):
    stall = make_stall(test_election)

    with (
        patch.object(mailgun, "get_mail_template", return_value="") as template,
        patch.object(mailgun, "send"),
    ):
        mailgun.send_stall_submitted_email(stall)

    params = template.call_args.args[1]
    assert f"?stall_id={stall.ulid}&" in params["STALL_EDIT_URL"]


@pytest.mark.django_db
def test_approved_email_edit_and_opt_out_links_use_the_ulid(test_election):
    stall = make_stall(test_election)

    with (
        patch.object(mailgun, "get_mail_template", return_value="") as template,
        patch.object(mailgun, "send"),
    ):
        mailgun.send_stall_approved_email(stall)

    params = template.call_args.args[1]
    assert f"?stall_id={stall.ulid}&" in params["STALL_EDIT_URL"]
    assert f"&stall_id={stall.ulid}&" in params["CONFIRM_OPTOUT_URL"]


# ---------------------------------------------------------------------------
# The edit and opt-out routes accept a ULID or, for older links, the numeric id
# ---------------------------------------------------------------------------


def retrieve(stall_id, token: str, signature: str):
    request = APIRequestFactory().get(
        f"/api/0.1/stalls/{stall_id}/", {"token": token, "signature": signature}
    )
    return StallsViewSet.as_view({"get": "retrieve"})(request, pk=str(stall_id))


@pytest.mark.django_db
@pytest.mark.parametrize("use_ulid", [True, False])
def test_edit_link_opens_the_stall_by_ulid_or_numeric_id(open_election, use_ulid):
    stall = make_stall(open_election)
    signature = make_confirmation_hash(stall.id, "token")

    response = retrieve(stall.ulid if use_ulid else stall.id, "token", signature)

    assert response.status_code == 200
    assert response.data["name"] == stall.name


@pytest.mark.django_db
def test_a_ulid_without_a_valid_signature_is_refused(open_election):
    stall = make_stall(open_election)

    response = retrieve(stall.ulid, "token", "not-the-signature")

    assert response.status_code == 403


@pytest.mark.django_db
def test_an_unknown_ulid_is_not_found(open_election):
    response = retrieve(new_ulid(), "token", "signature")

    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("use_ulid", [True, False])
def test_opt_out_link_works_by_ulid_or_numeric_id(test_election, use_ulid):
    stall = make_stall(test_election)
    request = APIRequestFactory().get(
        "/api/0.1/mail/opt_out/",
        {
            "stall_id": stall.ulid if use_ulid else stall.id,
            "token": "token",
            "signature": make_confirmation_hash(stall.id, "token"),
        },
    )

    response = MailManagementViewSet.as_view({"get": "opt_out"})(request)

    assert response.status_code == 200
    stall.refresh_from_db()
    assert stall.mail_confirmed is False


# ---------------------------------------------------------------------------
# The backfill migration, on a synthetic dataset
# ---------------------------------------------------------------------------

BACKFILL = importlib.import_module(
    "demsausage.app.migrations.0063_backfill_stall_ulids"
)


@pytest.mark.django_db
def test_backfill_migration_on_a_synthetic_dataset(test_election, settings):
    """Undo step 3, blank the ULIDs, then run steps 2 and 3 as `migrate` would."""
    # The suite runs with --no-migrations; load the real migration files here.
    settings.MIGRATION_MODULES = {}
    loader = MigrationLoader(connection)
    step_2 = ("app", "0063_backfill_stall_ulids")
    step_3 = ("app", "0064_stalls_ulid_not_null")
    # Migration.apply() and unapply() both take the state before the migration.
    state_after_step_2 = loader.project_state(step_2)
    make_required = loader.get_migration(*step_3)

    # Back to step 1's schema: ULID nullable and not unique.
    with connection.schema_editor() as editor:
        make_required.unapply(state_after_step_2, editor)

    # A season of stalls: submitted over six weeks, oldest not always lowest id,
    # some in the same millisecond, some edited, and some since deleted.
    rng = random.Random(8)
    start = datetime(2027, 2, 1, tzinfo=timezone.utc)
    with patch("demsausage.app.signals.send_discord_webhook_message"):
        stalls = [make_stall(test_election, name=f"Stall {n}") for n in range(300)]
        for stall in stalls[::7]:
            stall.description = "Edited"
            stall.save()
    for stall in stalls:
        reported = start + timedelta(milliseconds=rng.randrange(42 * 24 * 3600 * 1000))
        Stalls.objects.filter(id=stall.id).update(reported_timestamp=reported)
    same_moment = start + timedelta(days=3)
    Stalls.objects.filter(id__in=[s.id for s in stalls[100:110]]).update(
        reported_timestamp=same_moment
    )
    deleted_ids = [stall.id for stall in stalls[200:205]]
    Stalls.objects.filter(id__in=deleted_ids).delete()

    HistoricalStalls = Stalls.history.model
    Stalls.objects.update(ulid=None)
    HistoricalStalls.objects.update(ulid=None)

    BACKFILL.backfill_stall_ulids(state_after_step_2.apps, None)

    # Step 3 adds a unique constraint; fire the deferred foreign key checks
    # first, as Postgres won't alter a table with pending trigger events.
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    with connection.schema_editor() as editor:
        make_required.apply(state_after_step_2, editor)

    # Every stall has a ULID holding its reported time, in the stalls' order.
    rows = list(Stalls.objects.order_by("reported_timestamp", "id"))
    assert len(rows) == 295
    assert all(is_ulid(row.ulid) for row in rows)
    assert [row.ulid for row in rows] == sorted(row.ulid for row in rows)
    assert len({row.ulid for row in rows}) == len(rows)
    for row in rows:
        reported_ms = int(row.reported_timestamp.timestamp() * 1000)
        # Same-millisecond stalls step the random part, which can carry into the time.
        assert reported_ms <= ulid_milliseconds(row.ulid) <= reported_ms + 1

    # History rows share their stall's ULID, deleted stalls included.
    ulids_by_id = {row.id: row.ulid for row in rows}
    for stall_id, ulids in history_ulids_by_stall(HistoricalStalls).items():
        assert len(ulids) == 1
        if stall_id in ulids_by_id:
            assert ulids == {ulids_by_id[stall_id]}
        else:
            assert stall_id in deleted_ids

    # And the column is required and unique again.
    with pytest.raises(IntegrityError), transaction.atomic():
        Stalls.objects.filter(id=rows[0].id).update(ulid=rows[1].ulid)


def history_ulids_by_stall(HistoricalStalls) -> dict[int, set[str]]:
    """Map each stall id in history to the set of ULIDs its history rows have."""
    result: dict[int, set[str]] = {}
    for stall_id, ulid in HistoricalStalls.objects.values_list("id", "ulid"):
        assert ulid is not None
        result.setdefault(stall_id, set()).add(ulid)
    return result
