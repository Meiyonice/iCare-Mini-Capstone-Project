"""Route reports to offices instead of to people.

* A report now carries one or more tags (``categories``) and the office that owns
  it (``owning_department``), resolved from those tags.
* The staff-involved exclusion list becomes a single toggle that sends the case
  to the Dean's Office. The student names nobody.
* Per-person assignment, the shared pool and transfers are gone. Their tables are
  dropped; the report, its conversation, its status history and every audit entry
  are kept, so the case file itself is complete.
"""

from django.db import migrations, models
import django.db.models.deletion


DEPARTMENT_CHOICES = [
    ("GAD", "Gender and Development (GAD) Office"),
    ("GUIDANCE", "Guidance Office"),
    ("REGISTRAR", "Registrar's Office"),
    ("OSAS", "Office of Student Affairs and Services (OSAS)"),
    ("DEANS", "Dean's Office"),
]

# Mirrors reports.catalog at the time of this migration.
CATEGORY_DEPARTMENTS = {
    "bullying": ("GUIDANCE", "OSAS"),
    "harassment": ("GAD", "GUIDANCE"),
    "discrimination": ("GAD", "OSAS"),
    "violence-or-threats": ("OSAS", "GUIDANCE"),
    "academic-concerns": ("REGISTRAR", "DEANS"),
    "personnel-concerns": ("DEANS",),
    "facility-safety": ("OSAS",),
    "other": ("OSAS",),
}

DEFAULT_DEPARTMENT = "OSAS"


def forwards(apps, schema_editor):
    Report = apps.get_model("reports", "Report")
    Category = apps.get_model("reports", "Category")
    ReportDepartment = apps.get_model("reports", "ReportDepartment")

    for report in Report.objects.all().prefetch_related("involved_staff"):
        category = Category.objects.filter(pk=report.category_id).first()
        departments = list(CATEGORY_DEPARTMENTS.get(category.slug, ())) if category else []
        if not departments:
            departments = [DEFAULT_DEPARTMENT]

        staff_involved = report.involved_staff.exists() if hasattr(
            report, "involved_staff"
        ) else False
        if staff_involved:
            owning = "DEANS"
            involved = ["DEANS"] + [code for code in departments if code != "DEANS"]
        else:
            owning = departments[0]
            involved = departments

        report.owning_department = owning
        report.staff_involved = staff_involved
        report.save(update_fields=["owning_department", "staff_involved"])
        if category is not None:
            report.categories.add(category)

        for code in involved:
            ReportDepartment.objects.create(
                report=report,
                department=code,
                role="owner" if code == owning else "coordinating",
                status="active",
            )


def backwards(apps, schema_editor):
    # The routing is derived data; the original single category is restored by
    # the schema rollback below, and the per-person assignment cannot be.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("reports", "0006_remove_report_secret_hash"),
        ("accounts", "0010_roles_and_departments"),
    ]

    operations = [
        migrations.AddField(
            model_name="report",
            name="owning_department",
            field=models.CharField(
                choices=DEPARTMENT_CHOICES,
                db_index=True,
                default=DEFAULT_DEPARTMENT,
                help_text="The office responsible for this report.",
                max_length=24,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="report",
            name="staff_involved",
            field=models.BooleanField(
                default=False,
                help_text="The concern involves a member of school personnel.",
            ),
        ),
        migrations.AddField(
            model_name="report",
            name="categories",
            field=models.ManyToManyField(
                help_text="Tags chosen by the student.",
                related_name="reports",
                to="reports.category",
            ),
        ),
        migrations.AddField(
            model_name="reportmessage",
            name="sender_department",
            field=models.CharField(
                blank=True, choices=DEPARTMENT_CHOICES, default="", max_length=24
            ),
            preserve_default=False,
        ),
        migrations.CreateModel(
            name="ReportDepartment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("department", models.CharField(choices=DEPARTMENT_CHOICES, db_index=True, max_length=24)),
                ("role", models.CharField(choices=[("owner", "Lead office"), ("coordinating", "Coordinating office")], default="coordinating", max_length=16)),
                ("status", models.CharField(choices=[("active", "Involved"), ("pending", "Awaiting acceptance"), ("declined", "Declined")], db_index=True, default="active", max_length=12)),
                ("reason", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.CharField(blank=True, max_length=255)),
                ("decided_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="coordination_requests_decided", to="accounts.user")),
                ("report", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="involvements", to="reports.report")),
                ("requested_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="coordination_requests_sent", to="accounts.user")),
            ],
            options={
                "verbose_name": "Report department",
                "verbose_name_plural": "Report departments",
                "ordering": ["created_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="reportdepartment",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["active", "pending"])),
                fields=("report", "department"),
                name="unique_open_department_per_report",
            ),
        ),
        migrations.RunPython(forwards, backwards),
        # The old index on (assigned_to, status) has to go before its column:
        # SQLite rebuilds the table for a dropped column and would try to
        # recreate an index that no longer has a field to point at.
        migrations.RemoveIndex(
            model_name="report",
            name="reports_rep_assigne_f77543_idx",
        ),
        migrations.RemoveField(model_name="report", name="category"),
        migrations.RemoveField(model_name="report", name="assigned_to"),
        migrations.RemoveField(model_name="report", name="assigned_at"),
        migrations.RemoveField(model_name="report", name="assignment_status"),
        migrations.RemoveField(model_name="report", name="acknowledged_at"),
        migrations.RemoveField(model_name="report", name="acknowledged_by"),
        migrations.RemoveField(model_name="report", name="involved_staff"),
        migrations.RemoveField(model_name="category", name="default_department"),
        migrations.DeleteModel(name="ReportTransfer"),
        migrations.DeleteModel(name="ReportAssignment"),
    ]
