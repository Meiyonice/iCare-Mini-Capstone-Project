from django.db import migrations


class Migration(migrations.Migration):
    """Retire the anonymous lookup credential.

    Every report is submitted by a signed-in student, so a reference plus a
    second one-time secret added an unauthenticated read path to the case
    conversation without solving a problem the account did not already solve.
    The report number remains the human-readable reference.
    """

    dependencies = [
        ("reports", "0005_reporttransfer_report_assignment_status_and_more"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="report",
            name="secret_hash",
        ),
    ]
