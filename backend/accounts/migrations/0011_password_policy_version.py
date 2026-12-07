"""Add the password-policy stamp and ask older accounts to update once.

Existing hashes are left exactly as they are: the migration only records which
policy version each account's password was created under and flags the accounts
that predate this one. A flagged account can still sign in; the backend then
allows only the password-change endpoint until it sets a password that satisfies
the current policy.
"""

from django.db import migrations, models

POLICY_VERSION = 2


def flag_outdated_passwords(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.filter(
        password_policy_version__lt=POLICY_VERSION,
        deleted_at__isnull=True,
    ).update(must_change_password=True)


def unflag(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.filter(password_policy_version__lt=POLICY_VERSION).update(
        must_change_password=False
    )


class Migration(migrations.Migration):
    dependencies = [("accounts", "0010_roles_and_departments")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="password_policy_version",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.RunPython(flag_outdated_passwords, unflag),
    ]
