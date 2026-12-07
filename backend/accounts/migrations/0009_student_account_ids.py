from django.db import migrations


def student_ids_as_account_ids(apps, schema_editor):
    """Sign every existing student in with their verified Student ID.

    Students used to choose their own Account ID at registration, which allowed
    staff-style names (``ADM-…``, ``STF-…``) and meant a forgotten username had
    no recovery path. The Student ID is already unique and verified, so it
    becomes the Account ID. A rename is skipped when another account already
    holds that name, so the migration never fails on a pre-existing collision.
    """
    User = apps.get_model("accounts", "User")
    students = (
        User.objects.filter(role="student", student_record__isnull=False)
        .select_related("student_record")
        .order_by("pk")
    )
    for user in students:
        student_id = (user.student_record.student_id or "").strip()
        if not student_id or user.username == student_id:
            continue
        if User.objects.filter(username__iexact=student_id).exclude(pk=user.pk).exists():
            continue
        user.username = student_id
        user.save(update_fields=["username"])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0008_systemsettings_recommendation_weights_and_more"),
    ]

    operations = [
        migrations.RunPython(student_ids_as_account_ids, migrations.RunPython.noop),
    ]
