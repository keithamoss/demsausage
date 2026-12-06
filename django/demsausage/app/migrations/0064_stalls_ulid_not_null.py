# A8 step 3 of 3: every stall has a ULID now, so make it required and unique.

from django.db import migrations, models

import demsausage.app.sausage.ulids


class Migration(migrations.Migration):
    dependencies = [
        ("app", "0063_backfill_stall_ulids"),
    ]

    operations = [
        migrations.AlterField(
            model_name="stalls",
            name="ulid",
            field=models.CharField(
                default=demsausage.app.sausage.ulids.new_ulid,
                editable=False,
                max_length=26,
                unique=True,
            ),
        ),
        migrations.AlterField(
            model_name="historicalstalls",
            name="ulid",
            field=models.CharField(
                db_index=True,
                default=demsausage.app.sausage.ulids.new_ulid,
                editable=False,
                max_length=26,
            ),
        ),
    ]
