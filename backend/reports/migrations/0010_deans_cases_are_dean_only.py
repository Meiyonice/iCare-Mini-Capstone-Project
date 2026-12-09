"""A Dean's Office case is the Dean's Office's alone.

Reports that involve school personnel were routed to the Dean's Office with the
tagged offices coordinating. The rule is now that such a report goes straight to
the Dean's Office, so this removes the other offices' involvement rows. The
report, its owner, its history and its messages are untouched.
"""

from django.db import migrations


def remove_other_offices(apps, schema_editor):
    ReportDepartment = apps.get_model("reports", "ReportDepartment")
    ReportDepartment.objects.filter(report__owning_department="DEANS").exclude(
        department="DEANS"
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("reports", "0009_category_department_routing")]

    operations = [
        migrations.RunPython(remove_other_offices, migrations.RunPython.noop),
    ]
