from django.db import migrations


def create_settings(apps, schema_editor):
    SystemSettings = apps.get_model("accounts", "SystemSettings")
    SystemSettings.objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_initial")]

    operations = [migrations.RunPython(create_settings, migrations.RunPython.noop)]
