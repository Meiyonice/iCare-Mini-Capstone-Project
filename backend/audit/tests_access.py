"""Audit log access: administrators read it, nobody else does.

Coordinators used to get a read-only slice of the report trail. With the role
retired, oversight belongs to the administrator alone; personnel work their own
office's reports and have no log access at all.
"""

from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditCategory, AuditLog


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        full_name=extra.pop("full_name", username.title()),
        department=extra.pop("department", ""),
        **extra,
    )


class AuditAccessTests(APITestCase):
    def setUp(self):
        self.admin = make_user("admin.audit", role=Role.ADMIN, department="DEANS")
        self.staff = make_user("staff.audit", department="GUIDANCE")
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

    def test_personnel_cannot_read_the_audit_log(self):
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get("/api/audit/").status_code, 403)

    def test_personnel_cannot_read_the_security_log(self):
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get("/api/security/").status_code, 403)

    def test_student_cannot_read_any_log(self):
        self.client.force_authenticate(user=self.student)
        self.assertEqual(self.client.get("/api/audit/").status_code, 403)
        self.assertEqual(self.client.get("/api/security/").status_code, 403)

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

    def test_admin_can_filter_by_category(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/audit/?category=account")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            all(row["category"] == "account" for row in response.data["results"])
        )

    def test_an_anonymous_submission_is_never_attributed_to_the_student(self):
        # The student entry above is a confidential report, so it keeps its
        # actor; an anonymous one is redacted at write time. Reading the trail
        # must show that redaction rather than a name.
        AuditLog.objects.create(
            actor=None,
            actor_name="Anonymous student",
            category=AuditCategory.REPORT,
            action="report.created",
            target_type="Report",
            target_id="99",
            metadata={"report_type": "anonymous", "actor_redacted": True},
            ip_address="",
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/audit/?search=99")
        row = next(
            entry for entry in response.data["results"] if entry["target_id"] == "99"
        )
        self.assertEqual(row["actor_name"], "Anonymous student")
        self.assertIsNone(row["actor_username"])
        self.assertFalse(row["ip_address"])
