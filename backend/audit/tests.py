from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Role, User
from audit.models import AuditCategory, AuditLog
from audit.services import record
from reports.models import Category, Report, ReportType


class AuditServiceTests(TestCase):
    def test_anonymous_report_audit_entry_redacts_the_student(self):
        student = User.objects.create_user(
            username="student.ana",
            password="StrongPass!2026",
            role=Role.STUDENT,
            full_name="Ana Reyes",
        )
        category = Category.objects.get_or_create(slug="harassment", defaults={"name": "Harassment"})[0]
        report = Report.objects.create(
            report_type=ReportType.ANONYMOUS,
            title="Anonymous concern",
            description="A detailed description that is long enough.",
            submitted_by=student,
        )
        report.categories.set([category])

        entry = record("report.created", actor=student, target=report)
        self.assertIsNone(entry.actor_id)
        self.assertEqual(entry.actor_name, "Anonymous student")
        self.assertEqual(entry.category, AuditCategory.REPORT)
        self.assertTrue(entry.metadata.get("actor_redacted"))
        self.assertNotIn("Ana Reyes", str(entry.metadata))

    def test_confidential_report_keeps_the_student_link(self):
        student = User.objects.create_user(
            username="student.bea",
            password="StrongPass!2026",
            role=Role.STUDENT,
            full_name="Bea Santos",
        )
        category = Category.objects.get_or_create(slug="safety", defaults={"name": "Safety"})[0]
        report = Report.objects.create(
            report_type=ReportType.CONFIDENTIAL,
            title="Named concern",
            description="A detailed description that is long enough.",
            submitted_by=student,
        )
        report.categories.set([category])

        entry = record("report.created", actor=student, target=report)
        self.assertEqual(entry.actor_id, student.pk)
        self.assertEqual(entry.actor_name, "Bea Santos")

    def test_audit_entries_are_append_only_in_django_admin(self):
        from audit.admin import AuditLogAdmin
        from django.contrib.admin.sites import AdminSite

        admin_view = AuditLogAdmin(AuditLog, AdminSite())
        request = type("Request", (), {"user": None})()
        self.assertFalse(admin_view.has_add_permission(request))
        self.assertFalse(admin_view.has_change_permission(request))
        self.assertFalse(admin_view.has_delete_permission(request))
