from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


OLD_TO_NEW = {
    "all": "students,staff,coordinators,administrators",
    "students": "students",
    "staff": "staff",
    "coordinators": "coordinators",
}


def forwards(apps, schema_editor):
    Announcement = apps.get_model("announcements", "Announcement")
    for announcement in Announcement.objects.all():
        announcement.audiences = OLD_TO_NEW.get(
            announcement.audience, "students,staff,coordinators,administrators"
        )
        announcement.save(update_fields=["audiences"])


def backwards(apps, schema_editor):
    Announcement = apps.get_model("announcements", "Announcement")
    for announcement in Announcement.objects.all():
        selected = [key for key in (announcement.audiences or "").split(",") if key]
        if len(selected) == 1:
            announcement.audience = selected[0]
        else:
            # The old field could describe only one group. Anything wider
            # collapses back to "all" so no recipients are silently dropped.
            announcement.audience = "all"
        announcement.save(update_fields=["audience"])


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("announcements", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="announcement",
            name="audiences",
            field=models.CharField(
                default="students,staff,coordinators,administrators",
                help_text="Comma-separated audience keys, for example students,staff.",
                max_length=100,
            ),
        ),
        migrations.AddField(
            model_name="announcement",
            name="revoked_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name="announcement",
            name="revoked_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="revoked_announcements",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(
            model_name="announcement",
            name="audience",
        ),
    ]
