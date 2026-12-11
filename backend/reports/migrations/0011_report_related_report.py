from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("reports", "0010_deans_cases_are_dean_only"),
    ]

    operations = [
        migrations.AddField(
            model_name="report",
            name="related_report",
            field=models.ForeignKey(
                blank=True,
                help_text="The earlier report this one follows up on, if any.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="follow_ups",
                to="reports.report",
            ),
        ),
    ]
