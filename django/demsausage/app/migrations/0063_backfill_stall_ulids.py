# A8 step 2 of 3: give every existing stall a ULID.

from django.db import migrations

from demsausage.app.sausage.ulids import encode_ulid, new_ulid, ulid_as_int


def backfill_stall_ulids(apps, schema_editor):
    """Give each stall a ULID from its `reported_timestamp`, then copy it into history.

    Stalls are taken oldest first (ties by id), and each ULID is made greater
    than the one before, so ULIDs sort in the same order as the stalls do.
    History rows for deleted stalls get a ULID of their own, one per stall id.
    """
    Stalls = apps.get_model("app", "Stalls")
    HistoricalStalls = apps.get_model("app", "HistoricalStalls")

    previous = None
    stalls = []
    for stall in Stalls.objects.filter(ulid__isnull=True).order_by(
        "reported_timestamp", "id"
    ):
        ulid = new_ulid(stall.reported_timestamp)

        # Two stalls in the same millisecond: step on from the previous ULID.
        if previous is not None and ulid <= previous:
            ulid = encode_ulid(ulid_as_int(previous) + 1)

        stall.ulid = ulid
        stalls.append(stall)
        previous = ulid
    Stalls.objects.bulk_update(stalls, ["ulid"], batch_size=1000)

    ulids_by_id = dict(Stalls.objects.values_list("id", "ulid"))
    history = list(HistoricalStalls.objects.filter(ulid__isnull=True))
    for row in history:
        if row.id not in ulids_by_id:
            ulids_by_id[row.id] = new_ulid(row.reported_timestamp)
        row.ulid = ulids_by_id[row.id]
    HistoricalStalls.objects.bulk_update(history, ["ulid"], batch_size=1000)


class Migration(migrations.Migration):
    dependencies = [
        ("app", "0062_stalls_ulid_nullable"),
    ]

    operations = [
        migrations.RunPython(backfill_stall_ulids, migrations.RunPython.noop),
    ]
