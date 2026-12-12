"""Regression tests for the post-audit privacy and validation fixes.

Covered here:

* an anonymous report never exposes the earlier report it continues;
* a follow-up of a confidential report cannot be filed anonymously;
* only the office handling a case may change its priority;
* a mistyped date filter is a 400, not a 500.
"""

from rest_framework.test import APITestCase

from accounts.models import Notification, Role, User
from reports.coordination import setup_involvements
from reports.models import Category, Report, ReportType


def make_user(username, role, department="", full_name=None):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        department=department,
        full_name=full_name or username.replace(".", " ").title(),
    )


def make_report(student, report_type, owning, involved=None, **extra):
    report = Report.objects.create(
        report_type=report_type,
        title=extra.pop("title", "A concern worth following up"),
        description="A description long enough to pass the server rules.",
        submitted_by=student,
        owning_department=owning,
        **extra,
    )
    report.categories.set([Category.objects.get(slug="facility-safety")])
    setup_involvements(report, owning, [owning, *(involved or [])])
    return report


class FollowUpPrivacyTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.get(slug="facility-safety")
        self.student = make_user("2023-00201", Role.STUDENT, full_name="Ana Reyes")
        self.osas = make_user("STF-2026-0011", Role.PERSONNEL, "OSAS")
        self.guidance = make_user("STF-2026-0012", Role.PERSONNEL, "GUIDANCE")
        self.deans = make_user("STF-2026-0013", Role.PERSONNEL, "DEANS")
        self.admin = make_user("ADM-2026-011", Role.ADMIN, "DEANS")

        self.parent = make_report(
            self.student,
            ReportType.CONFIDENTIAL,
            "OSAS",
            ["GUIDANCE"],
            title="Named concern about a classmate",
        )

    def submit_follow_up(self, report_type):
        self.client.force_authenticate(user=self.student)
        return self.client.post(
            "/api/reports/",
            {
                "report_type": report_type,
                "categories": [self.category.pk],
                "title": "What happened afterwards",
                "description": "The situation continued after the first report.",
                "related_report": self.parent.pk,
            },
            format="json",
        )

    def test_anonymous_follow_up_of_confidential_report_is_rejected(self):
        response = self.submit_follow_up(ReportType.ANONYMOUS)

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("report_type", response.data)
        self.assertFalse(Report.objects.filter(title="What happened afterwards").exists())

    def test_confidential_follow_up_is_accepted_and_linked(self):
        response = self.submit_follow_up(ReportType.CONFIDENTIAL)

        self.assertEqual(response.status_code, 201, response.data)
        child = Report.objects.get(pk=response.data["id"])
        self.assertEqual(child.related_report_id, self.parent.pk)
        self.assertEqual(child.report_type, ReportType.CONFIDENTIAL)
        # A confidential follow-up keeps its link in the admin notification.
        admin = User.objects.get(username="ADM-2026-011")
        bodies = Notification.objects.filter(
            user=admin, kind=Notification.Kind.NEW_REPORT
        ).values_list("body", flat=True)
        self.assertTrue(
            any(f"follow-up of #{self.parent.report_number}" in body for body in bodies),
            list(bodies),
        )

    def test_admin_notification_omits_followup_link_for_anonymous(self):
        parent = make_report(
            self.student,
            ReportType.ANONYMOUS,
            "OSAS",
            ["GUIDANCE"],
            title="Original anonymous concern",
        )
        self.client.force_authenticate(user=self.student)
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": ReportType.ANONYMOUS,
                "categories": [self.category.pk],
                "title": "Follow-up after the anonymous concern",
                "description": "The situation continued after the first report.",
                "related_report": parent.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        # The anonymous follow-up must not tell the admin it continues a
        # case, because the link itself is hidden from non-involved offices.
        admin = User.objects.get(username="ADM-2026-011")
        bodies = Notification.objects.filter(
            user=admin, kind=Notification.Kind.NEW_REPORT
        ).values_list("body", flat=True)
        self.assertTrue(bodies.exists(), list(bodies))
        for body in bodies:
            self.assertNotIn("follow-up of #", body, body)

    def test_anonymous_follow_up_hides_parent_in_staff_payloads(self):
        child = make_report(
            self.student,
            ReportType.ANONYMOUS,
            "OSAS",
            ["GUIDANCE"],
            related_report=self.parent,
            title="Anonymous follow-up",
        )

        self.client.force_authenticate(user=self.guidance)

        detail = self.client.get(f"/api/reports/staff/{child.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertIsNone(detail.data["follow_up_of"])

        parent_detail = self.client.get(f"/api/reports/staff/{self.parent.pk}/")
        self.assertEqual(parent_detail.status_code, 200)
        self.assertEqual(parent_detail.data["follow_ups"], [])

        listing = self.client.get("/api/reports/staff/?search=Anonymous%20follow-up")
        self.assertEqual(listing.status_code, 200)
        rows = listing.data["results"]
        self.assertEqual(len(rows), 1, rows)
        self.assertIsNone(rows[0]["follow_up_of"])

    def test_confidential_parent_is_hidden_from_an_office_not_on_that_case(self):
        hidden_parent = make_report(
            self.student,
            ReportType.CONFIDENTIAL,
            "DEANS",
            title="Dean's Office case",
        )
        child = make_report(
            self.student,
            ReportType.CONFIDENTIAL,
            "GUIDANCE",
            ["OSAS"],
            related_report=hidden_parent,
            title="Guidance follow-up",
        )

        self.client.force_authenticate(user=self.guidance)
        response = self.client.get(f"/api/reports/staff/{child.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["follow_up_of"])

    def test_admin_can_see_a_confidential_parent_it_may_open(self):
        self.client.force_authenticate(user=self.admin)
        child = make_report(
            self.student,
            ReportType.CONFIDENTIAL,
            "OSAS",
            related_report=self.parent,
            title="Visible to oversight",
        )

        response = self.client.get(f"/api/reports/staff/{child.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["follow_up_of"]["id"], self.parent.pk)


class PriorityAuthorityTests(APITestCase):
    def setUp(self):
        self.student = make_user("2023-00202", Role.STUDENT)
        self.osas = make_user("STF-2026-0021", Role.PERSONNEL, "OSAS")
        self.guidance = make_user("STF-2026-0022", Role.PERSONNEL, "GUIDANCE")
        self.admin = make_user("ADM-2026-021", Role.ADMIN, "DEANS")
        self.report = make_report(
            self.student,
            ReportType.ANONYMOUS,
            "OSAS",
            ["GUIDANCE"],
            title="Priority ownership check",
        )

    def change_priority(self, user):
        self.client.force_authenticate(user=user)
        return self.client.post(
            f"/api/reports/staff/{self.report.pk}/priority/",
            {"priority": "critical", "reason": "A student may be in danger."},
            format="json",
        )

    def test_coordinating_office_cannot_change_priority(self):
        response = self.change_priority(self.guidance)

        self.assertEqual(response.status_code, 403, response.data)
        self.report.refresh_from_db()
        self.assertEqual(self.report.priority, "normal")

    def test_owning_office_can_change_priority(self):
        response = self.change_priority(self.osas)

        self.assertEqual(response.status_code, 200, response.data)
        self.report.refresh_from_db()
        self.assertEqual(self.report.priority, "critical")

    def test_administrator_can_change_priority(self):
        response = self.change_priority(self.admin)

        self.assertEqual(response.status_code, 200, response.data)
        self.report.refresh_from_db()
        self.assertEqual(self.report.priority, "critical")


class DateFilterValidationTests(APITestCase):
    def setUp(self):
        self.student = make_user("2023-00203", Role.STUDENT)
        self.osas = make_user("STF-2026-0031", Role.PERSONNEL, "OSAS")
        self.admin = make_user("ADM-2026-031", Role.ADMIN, "DEANS")
        make_report(self.student, ReportType.ANONYMOUS, "OSAS")

    def test_staff_report_list_rejects_a_bad_date(self):
        self.client.force_authenticate(user=self.osas)

        response = self.client.get("/api/reports/staff/?date_from=notadate")

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("date_from", response.data)

    def test_student_report_list_rejects_a_bad_date(self):
        self.client.force_authenticate(user=self.student)

        response = self.client.get("/api/reports/?date_to=nope")

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("date_to", response.data)

    def test_audit_and_security_lists_reject_a_bad_date(self):
        self.client.force_authenticate(user=self.admin)

        for path in ("/api/audit/?date_to=nope", "/api/security/?date_from=notadate"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 400, response.data)

    def test_valid_dates_still_filter(self):
        self.client.force_authenticate(user=self.osas)

        response = self.client.get(
            "/api/reports/staff/?date_from=2020-01-01&date_to=2999-12-31"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data["results"]), 1)
