# A8 step 1 of 3: add the stall ULID column, nullable so existing rows can be backfilled.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("app", "0061_alter_historicalmetapollingplaceslinks_type_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="stalls",
            name="ulid",
            field=models.CharField(editable=False, max_length=26, null=True),
        ),
        migrations.AddField(
            model_name="historicalstalls",
            name="ulid",
            field=models.CharField(editable=False, max_length=26, null=True),
        ),
    ]
