import care.utils.time_util
from django.db import migrations, models
from django.db.models import F


def start_when_set_up(apps, schema_editor):
    """The date alone counted from midnight, before the prices existed."""
    apps.get_model("care_beds", "BedCategory").objects.update(
        charge_from=F("created_date")
    )


class Migration(migrations.Migration):
    dependencies = [("care_beds", "0001_initial")]

    operations = [
        migrations.AlterField(
            model_name="bedcategory",
            name="charge_from",
            field=models.DateTimeField(default=care.utils.time_util.care_now),
        ),
        migrations.RunPython(start_when_set_up, migrations.RunPython.noop),
    ]
