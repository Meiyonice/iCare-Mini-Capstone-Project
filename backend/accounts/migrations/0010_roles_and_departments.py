"""Simplify roles and make departments a fixed code list.

* Coordinators become department personnel. Their accounts keep every report,
  message and audit record; only the role value changes, and the oversight that
  role used to carry now belongs to the administrator.
* Department values become the stored office codes (GUIDANCE, GAD, …) instead of
  free text, so routing and access checks compare one stable value.
* The role-permission matrix and the two assignment-only account fields go: the
  capabilities now live in code (accounts.permissions).
"""

from django.db import migrations, models


DEPARTMENT_CHOICES = [
    ("GAD", "Gender and Development (GAD) Office"),
    ("GUIDANCE", "Guidance Office"),
    ("REGISTRAR", "Registrar's Office"),
    ("OSAS", "Office of Student Affairs and Services (OSAS)"),
    ("DEANS", "Dean's Office"),
]

# The free-text values the previous build stored, mapped to the office codes.
LEGACY_DEPARTMENTS = {
    "guidance office": "GUIDANCE",
    "guidance": "GUIDANCE",
    "gender and development (gad) office": "GAD",
    "gender and development office": "GAD",
    "gad": "GAD",
    "gad office": "GAD",
    "registrar's office": "REGISTRAR",
    "registrars office": "REGISTRAR",
    "registrar": "REGISTRAR",
    "office of student affairs and services (osas)": "OSAS",
    "office of student affairs and services": "OSAS",
    "student affairs": "OSAS",
    "osas": "OSAS",
    "dean's office": "DEANS",
    "deans office": "DEANS",
    "college of deans": "DEANS",
}

# Notification kinds that belonged to removed workflows. Their rows are kept,
# relabelled as a general report update, so nothing disappears from a user's bell.
RETIRED_KINDS = {
    "pool_report_available": "report_update",
    "report_claimed": "report_update",
    "report_released": "report_update",
    "transfer_requested": "report_update",
    "transfer_accepted": "report_update",
    "transfer_declined": "report_update",
    "transfer_cancelled": "report_update",
    "reassignment": "report_update",
    "report_needs_independent": "report_update",
    "assignment_pending": "report_update",
    "assignment_ack_delayed": "report_update",
    "staff_update_requested": "report_update",
    "report_triage": "report_update",
    "disclosure_request": "security_alert",
    "disclosure_decision": "security_alert",
    "disclosure_access": "security_alert",
    "disclosure_revoked": "security_alert",
}

KIND_CHOICES = [
    ("access_expiring", "Access expiring soon"),
    ("access_expired", "Access expired"),
    ("report_update", "Report update"),
    ("new_report", "New report for your office"),
    ("coordination_requested", "Coordination requested"),
    ("coordination_accepted", "Coordination accepted"),
    ("coordination_declined", "Coordination declined"),
    ("new_message", "New message"),
    ("security_alert", "Security alert"),
    ("system", "System announcement"),
    ("announcement", "Announcement"),
    ("maintenance", "Maintenance notice"),
    ("report_overdue", "Report overdue"),
    ("critical_escalation", "Critical escalation"),
]


def forwards(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Notification = apps.get_model("accounts", "Notification")

    for user in User.objects.exclude(department=""):
        code = LEGACY_DEPARTMENTS.get((user.department or "").strip().lower())
        if code:
            user.department = code
            user.save(update_fields=["department"])

    # Coordinators were staff with oversight. They become personnel; the
    # administrator keeps the oversight, so no capability is lost.
    User.objects.filter(role="coordinator").update(role="personnel")

    for old, new in RETIRED_KINDS.items():
        Notification.objects.filter(kind=old).update(kind=new)


def backwards(apps, schema_editor):
    # Deliberately not reversible: turning personnel back into coordinators would
    # invent an oversight role the system no longer has.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0009_student_account_ids"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="department",
            field=models.CharField(
                blank=True,
                choices=DEPARTMENT_CHOICES,
                db_index=True,
                help_text="The office this account belongs to (personnel only).",
                max_length=24,
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                choices=[
                    ("student", "Student"),
                    ("personnel", "Department Personnel"),
                    ("admin", "Administrator"),
                ],
                default="student",
                max_length=20,
            ),
        ),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(model_name="user", name="safeguarding_approver"),
        migrations.RemoveField(model_name="user", name="is_available"),
        migrations.DeleteModel(name="RolePermission"),
        migrations.RemoveField(model_name="systemsettings", name="disclosure_access_hours"),
        migrations.RemoveField(model_name="systemsettings", name="recommendation_count"),
        migrations.RemoveField(model_name="systemsettings", name="recommendation_weights"),
        migrations.AlterField(
            model_name="systemsettings",
            name="acknowledge_within_hours",
            field=models.PositiveSmallIntegerField(
                default=24, help_text="Target for a first response to a new report."
            ),
        ),
        migrations.AlterField(
            model_name="systemsettings",
            name="followup_within_hours",
            field=models.PositiveSmallIntegerField(
                default=72, help_text="Target for activity on a case that is still open."
            ),
        ),
        migrations.AlterField(
            model_name="notification",
            name="kind",
            field=models.CharField(
                choices=KIND_CHOICES, default="system", max_length=32
            ),
        ),
    ]
