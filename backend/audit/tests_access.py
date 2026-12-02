"""Audit log access: administrators see everything, coordinators see report work."""

from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditCategory, AuditLog


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


class CoordinatorAuditTests(APITestCase):
    def setUp(self):
        self.admin = make_user("admin.audit", role=Role.ADMIN)
        self.coordinator = make_user("coord.audit", role=Role.COORDINATOR)
        self.staff = make_user("staff.audit")
        self.student = make_user("student.audit", role=Role.STUDENT, full_name="Ana Reyes")

        self.report_entry = AuditLog.objects.create(
            actor=self.staff,
            actor_name="Staff Audit",
            category=AuditCategory.REPORT,
            action="report.status_changed",
            target_type="Report",
            target_id="12",
            metadata={"from_status": "submitted", "to_status": "under_review"},
            ip_address="127.0.0.1",
        )
        self.account_entry = AuditLog.objects.create(
            actor=self.admin,
            actor_name="Admin Audit",
            category=AuditCategory.ACCOUNT,
            action="user.created",
            metadata={"role": "personnel"},
            ip_address="127.0.0.1",
        )
        self.student_entry = AuditLog.objects.create(
            actor=self.student,
            actor_name="Ana Reyes",
            category=AuditCategory.REPORT,
            action="report.created",
            metadata={"report_type": "confidential"},
            ip_address="10.0.0.9",
        )

    def test_coordinator_sees_only_report_activity(self):
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.get("/api/audit/")
        self.assertEqual(response.status_code, 200)
        categories = {row["category"] for row in response.data["results"]}
        self.assertEqual(categories, {"report"})
        actions = {row["action"] for row in response.data["results"]}
        self.assertNotIn("user.created", actions)

    def test_coordinator_cannot_ask_for_other_categories(self):
        self.client.force_authenticate(user=self.coordinator)
        for category in ("account", "security", "system"):
            response = self.client.get(f"/api/audit/?category={category}")
            self.assertEqual(response.status_code, 200)
            # The requested category is ignored: only report activity comes back.
            self.assertTrue(
                all(row["category"] == "report" for row in response.data["results"]),
                category,
            )
            self.assertNotIn(
                "user.created", {row["action"] for row in response.data["results"]}
            )

    def test_coordinator_does_not_receive_reporter_identity_or_ip(self):
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.get("/api/audit/?search=Ana")
        self.assertEqual(response.status_code, 200)
        row = next(
            entry for entry in response.data["results"] if entry["action"] == "report.created"
        )
        self.assertEqual(row["actor_name"], "Student")
        self.assertIsNone(row["actor_username"])
        self.assertIsNone(row["ip_address"])

    def test_coordinator_cannot_open_the_security_log(self):
        self.client.force_authenticate(user=self.coordinator)
        self.assertEqual(self.client.get("/api/security/").status_code, 403)

    def test_staff_cannot_read_any_log(self):
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get("/api/audit/").status_code, 403)
        self.assertEqual(self.client.get("/api/security/").status_code, 403)

    def test_student_cannot_read_any_log(self):
        self.client.force_authenticate(user=self.student)
        self.assertEqual(self.client.get("/api/audit/").status_code, 403)

    def test_admin_sees_account_events_and_network_details(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/audit/")
        self.assertEqual(response.status_code, 200)
        actions = {row["action"] for row in response.data["results"]}
        self.assertIn("user.created", actions)
        row = next(
            entry for entry in response.data["results"] if entry["action"] == "user.created"
        )
        self.assertEqual(row["ip_address"], "127.0.0.1")
        self.assertEqual(row["id"], self.account_entry.pk)
