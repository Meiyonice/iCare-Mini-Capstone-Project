"""A resolved or closed report is readable but not chattable, for both sides."""

from rest_framework.test import APITestCase

from accounts.models import Role, User
from reports.catalog import routing_for
from reports.coordination import setup_involvements
from reports.models import (
    Category,
    Report,
    ReportStatus,
    ReportType,
)


def make_user(username, role, department="", full_name=None):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        department=department,
        full_name=full_name or username.title(),
    )


class ClosedConversationTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.get(slug="facility-safety")
        self.student = make_user("2023-00145", Role.STUDENT, full_name="Ana Reyes")
        self.staff = make_user("STF-2026-0001", Role.PERSONNEL, "OSAS", "Staff One")

        owning, involved = routing_for([self.category.slug])
        self.report = Report.objects.create(
            report_type=ReportType.ANONYMOUS,
            title="Already settled",
            description="A concern that has been resolved for this test.",
            submitted_by=self.student,
            owning_department=owning,
            status=ReportStatus.RESOLVED,
        )
        self.report.categories.set([self.category])
        setup_involvements(self.report, owning, involved)
        self.client.force_authenticate(user=self.student)

    def test_student_cannot_post_to_a_resolved_report(self):
        response = self.client.post(
            f"/api/reports/{self.report.pk}/messages/",
            {"body": "One more thing about this case."},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_staff_cannot_post_to_a_resolved_report(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/messages/",
            {"body": "Reopening this case."},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_student_can_still_read_the_closed_report_and_thread(self):
        self.client.force_authenticate(user=self.student)
        detail = self.client.get(f"/api/reports/{self.report.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertTrue(detail.data["is_closed"])
        self.assertEqual(
            self.client.get(f"/api/reports/{self.report.pk}/messages/").status_code, 200
        )
