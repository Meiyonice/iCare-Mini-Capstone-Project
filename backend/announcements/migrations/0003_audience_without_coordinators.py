"""The coordinator audience goes with the coordinator role.

Existing announcements keep their text and delivery; an audience that named
coordinators is rewritten to "staff", because those accounts are now department
personnel. Nobody who previously received an announcement loses it.
"""

from django.db import migrations, models


AUDIENCE_CHOICES = [
    ("students", "Students"),
    ("staff", "Department personnel"),
    ("administrators", "Administrators"),
]

ORDER = ["students", "staff", "administrators"]


def forwards(apps, schema_editor):
    Announcement = apps.get_model("announcements", "Announcement")
    for announcement in Announcement.objects.all():
        selected = {
            part.strip()
            for part in (announcement.audiences or "").split(",")
            if part.strip()
        }
        if "coordinators" in selected:
            selected.discard("coordinators")
            selected.add("staff")
        selected &= set(ORDER)
        announcement.audiences = ",".join(code for code in ORDER if code in selected)
        announcement.save(update_fields=["audiences"])


def backwards(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("announcements", "0002_audiences_revocation"),
    ]

    operations = [
        migrations.AlterField(
            model_name="announcement",
            name="audiences",
            field=models.CharField(
                default="students,staff,administrators",
                help_text="Comma-separated audience keys, for example students,staff.",
                max_length=100,
            ),
        ),
        migrations.RunPython(forwards, backwards),
    ]
