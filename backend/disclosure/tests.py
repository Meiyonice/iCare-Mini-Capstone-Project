from datetime import datetime, timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import Role, SystemSettings, User
from audit.models import AuditCategory, AuditLog
from disclosure.models import DisclosureRequest, DisclosureStatus
from reports.models import Category, Report, ReportType


def make_user(username, role, *, approver=False, full_name=None):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        full_name=full_name or username.replace(".", " ").title(),
        safeguarding_approver=approver,
    )


def make_anonymous(student, category, **kwargs):
    return Report.objects.create(
        report_type=ReportType.ANONYMOUS,
        category=category,
        title=kwargs.pop("title", "Anonymous concern"),
        description="A detailed description of the concern for testing.",
        submitted_by=student,
        **kwargs,
    )


class DisclosureWorkflowTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.get_or_create(
            slug="safety", defaults={"name": "Safety", "order": 1}
        )[0]
        self.student = make_user("student.ana", Role.STUDENT, full_name="Ana Reyes")
        self.admin = make_user("admin.one", Role.ADMIN, approver=True, full_name="Admin One")
        self.coordinator = make_user(
            "crd.one", Role.COORDINATOR, approver=True, full_name="Coordinator One"
        )
        self.plain_admin = make_user("admin.two", Role.ADMIN, full_name="Admin Two")
        self.report = make_anonymous(self.student, self.category)

    def login(self, user):
        self.client.force_authenticate(user=user)

    def request_disclosure(self, user, reason="Safeguarding risk needs follow-up."):
        self.login(user)
        return self.client.post(
            "/api/disclosure/requests/",
            {"report": self.report.pk, "reason": reason},
            format="json",
        )

    def test_non_approver_is_denied_everywhere(self):
        self.login(self.plain_admin)
        response = self.client.get("/api/disclosure/requests/")
        self.assertEqual(response.status_code, 403)
        response = self.client.post(
            "/api/disclosure/requests/",
            {"report": self.report.pk, "reason": "Need it."},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_two_person_rule_and_identity_reveal(self):
        created = self.request_disclosure(self.admin)
        self.assertEqual(created.status_code, 201)
        disclosure_id = created.data["id"]

        # The requester can never decide their own request.
        self.login(self.admin)
        self.assertEqual(
            self.client.post(f"/api/disclosure/requests/{disclosure_id}/approve/", {}, format="json").status_code,
            403,
        )

        self.login(self.coordinator)
        approved = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/approve/",
            {"note": "Verified with the guidance office."},
            format="json",
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.data["status"], DisclosureStatus.APPROVED)
        self.assertIsNotNone(approved.data["access_expires_at"])

        # Requester and approver may reveal; the reveal is logged.
        self.login(self.admin)
        revealed = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/identity/", {}, format="json"
        )
        self.assertEqual(revealed.status_code, 200)
        self.assertEqual(revealed.data["identity"]["full_name"], "Ana Reyes")
        self.assertEqual(len(revealed.data["access_logs"]), 1)

        self.login(self.coordinator)
        second = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/identity/", {}, format="json"
        )
        self.assertEqual(second.status_code, 200)
        self.assertEqual(len(second.data["access_logs"]), 2)

        # A third approver who was not part of the decision cannot read it.
        outsider = make_user("crd.two", Role.COORDINATOR, approver=True)
        self.login(outsider)
        blocked = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/identity/", {}, format="json"
        )
        self.assertEqual(blocked.status_code, 403)

        # Every step is in the security trail.
        actions = set(
            AuditLog.objects.filter(category=AuditCategory.SECURITY).values_list(
                "action", flat=True
            )
        )
        self.assertIn("disclosure.requested", actions)
        self.assertIn("disclosure.approved", actions)
        self.assertIn("disclosure.identity_viewed", actions)

    def test_denial_keeps_identity_hidden(self):
        created = self.request_disclosure(self.admin)
        disclosure_id = created.data["id"]

        self.login(self.coordinator)
        denied = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/deny/",
            {"note": "Not enough evidence."},
            format="json",
        )
        self.assertEqual(denied.status_code, 200)
        self.assertEqual(denied.data["status"], DisclosureStatus.DENIED)

        self.login(self.admin)
        blocked = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/identity/", {}, format="json"
        )
        self.assertEqual(blocked.status_code, 403)

    def test_expiry_and_revoke_close_access(self):
        created = self.request_disclosure(self.admin)
        disclosure_id = created.data["id"]
        self.login(self.coordinator)
        self.client.post(f"/api/disclosure/requests/{disclosure_id}/approve/", {}, format="json")

        disclosure = DisclosureRequest.objects.get(pk=disclosure_id)
        disclosure.access_expires_at = timezone.now() - timedelta(minutes=1)
        disclosure.save(update_fields=["access_expires_at"])
        self.assertEqual(disclosure.effective_status, DisclosureStatus.EXPIRED)

        self.login(self.admin)
        expired = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/identity/", {}, format="json"
        )
        self.assertEqual(expired.status_code, 403)

        # A fresh approval window, then revoke it.
        disclosure.status = DisclosureStatus.APPROVED
        disclosure.access_expires_at = timezone.now() + timedelta(hours=2)
        disclosure.save(update_fields=["status", "access_expires_at"])
        revoked = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/revoke/",
            {"reason": "Concern resolved without identity."},
            format="json",
        )
        self.assertEqual(revoked.status_code, 200)
        self.assertEqual(revoked.data["status"], DisclosureStatus.REVOKED)
        blocked = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/identity/", {}, format="json"
        )
        self.assertEqual(blocked.status_code, 403)

    def test_one_open_request_per_report(self):
        first = self.request_disclosure(self.admin)
        self.assertEqual(first.status_code, 201)
        second = self.request_disclosure(self.coordinator)
        self.assertEqual(second.status_code, 400)

    def test_access_window_uses_system_setting(self):
        settings_obj = SystemSettings.load()
        settings_obj.disclosure_access_hours = 5
        settings_obj.save(update_fields=["disclosure_access_hours"])

        created = self.request_disclosure(self.admin)
        self.login(self.coordinator)
        approved = self.client.post(
            f"/api/disclosure/requests/{created.data['id']}/approve/", {}, format="json"
        )
        self.assertEqual(approved.status_code, 200)
        expires = approved.data["access_expires_at"]
        self.assertIsNotNone(expires)
        window = datetime.fromisoformat(expires) - timezone.now()
        self.assertGreater(window, timedelta(hours=4, minutes=58))
        self.assertLess(window, timedelta(hours=5, minutes=2))

    def test_revoke_is_only_offered_to_the_two_parties_and_admins(self):
        created = self.request_disclosure(self.admin)
        disclosure_id = created.data["id"]
        self.login(self.coordinator)
        self.client.post(f"/api/disclosure/requests/{disclosure_id}/approve/", {}, format="json")

        outsider = make_user("crd.four", Role.COORDINATOR, approver=True)
        self.login(outsider)
        detail = self.client.get(f"/api/disclosure/requests/{disclosure_id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertFalse(detail.data["can_revoke"])
        blocked = self.client.post(
            f"/api/disclosure/requests/{disclosure_id}/revoke/",
            {"reason": "Trying anyway."},
            format="json",
        )
        self.assertEqual(blocked.status_code, 403)

        self.login(self.admin)
        allowed = self.client.get(f"/api/disclosure/requests/{disclosure_id}/")
        self.assertTrue(allowed.data["can_revoke"])

    def test_report_status_payload_does_not_leak_identity(self):
        self.request_disclosure(self.admin)
        self.login(self.coordinator)
        response = self.client.get(f"/api/disclosure/report/{self.report.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_anonymous"])
        self.assertTrue(response.data["has_pending"])
        self.assertFalse(response.data["can_request"])
        self.assertNotIn("Ana Reyes", str(response.data))


class DisclosureAuditPrivacyTests(TestCase):
    def test_identity_is_only_in_the_identity_endpoint(self):
        """The request payloads never carry the reporter's name."""
        category = Category.objects.get_or_create(
            slug="safety-2", defaults={"name": "Safety", "order": 2}
        )[0]
        student = make_user("student.bea", Role.STUDENT, full_name="Bea Santos")
        admin = make_user("admin.three", Role.ADMIN, approver=True)
        coordinator = make_user("crd.three", Role.COORDINATOR, approver=True)
        report = make_anonymous(student, category)

        client = APIClient()
        client.force_authenticate(user=admin)
        created = client.post(
            "/api/disclosure/requests/",
            {"report": report.pk, "reason": "Risk assessment."},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        self.assertNotIn("Bea Santos", str(created.data))

        client.force_authenticate(user=coordinator)
        approved = client.post(
            f"/api/disclosure/requests/{created.data['id']}/approve/", {}, format="json"
        )
        self.assertNotIn("Bea Santos", str(approved.data))
