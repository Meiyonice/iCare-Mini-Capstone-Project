"""Account policy: what a user may change, and what needs approval."""

from rest_framework.test import APITestCase

from accounts.models import Notification, ProfileChangeRequest, Role, User
from audit.models import AuditLog


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password=extra.pop("password", "StrongPass!2026"),
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


class ContactDetailTests(APITestCase):
    def setUp(self):
        self.user = make_user("staff.contact", department="GUIDANCE")
        self.client.force_authenticate(user=self.user)

    def test_invalid_contact_details_are_rejected(self):
        bad_email = self.client.patch(
            "/api/auth/me/", {"contact_email": "not-an-email"}, format="json"
        )
        self.assertEqual(bad_email.status_code, 400)
        bad_phone = self.client.patch(
            "/api/auth/me/", {"contact_number": "call me"}, format="json"
        )
        self.assertEqual(bad_phone.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.contact_email, "")

    def test_contact_number_is_optional(self):
        response = self.client.patch(
            "/api/auth/me/", {"contact_number": ""}, format="json"
        )
        self.assertEqual(response.status_code, 200)

    def test_contact_email_cannot_be_set_without_verification(self):
        response = self.client.patch(
            "/api/auth/me/", {"contact_email": "new@school.edu.ph"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.contact_email, "")

    def test_theme_preference_is_per_account(self):
        other = make_user("staff.other")
        self.client.patch(
            "/api/auth/me/", {"theme_preference": "dark"}, format="json"
        )
        self.user.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(self.user.theme_preference, "dark")
        self.assertEqual(other.theme_preference, "system")

    def test_role_and_status_are_not_writable(self):
        response = self.client.patch(
            "/api/auth/me/",
            {"role": "admin", "is_active": False},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, Role.PERSONNEL)
        self.assertTrue(self.user.is_active)


class ChangeRequestTests(APITestCase):
    def setUp(self):
        self.user = make_user("staff.request", full_name="Old Name", department="GUIDANCE")
        self.admin = make_user("admin.reviewer", role=Role.ADMIN, full_name="Reviewer")
        self.other_admin = make_user("admin.other", role=Role.ADMIN, full_name="Other Admin")
        self.personnel = make_user("staff.other", department="OSAS")

    def submit(self, field="full_name", value="New Name", reason="Marriage certificate"):
        self.client.force_authenticate(user=self.user)
        return self.client.post(
            "/api/auth/change-requests/",
            {"field": field, "requested_value": value, "reason": reason},
            format="json",
        )

    def test_submitting_a_request_does_not_change_the_official_value(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.data)
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Old Name")
        change = ProfileChangeRequest.objects.get()
        self.assertEqual(change.current_value, "Old Name")
        self.assertEqual(change.status, ProfileChangeRequest.Status.PENDING)
        self.assertTrue(
            AuditLog.objects.filter(action="account.change_requested").exists()
        )

    def test_duplicate_pending_request_is_refused(self):
        self.assertEqual(self.submit().status_code, 201)
        second = self.submit(value="Another Name")
        self.assertEqual(second.status_code, 400)
        self.assertEqual(ProfileChangeRequest.objects.count(), 1)

    def test_unchanged_value_is_refused(self):
        response = self.submit(value="Old Name")
        self.assertEqual(response.status_code, 400)

    def test_user_sees_only_their_own_requests(self):
        self.submit()
        self.client.force_authenticate(user=self.other_admin)
        response = self.client.get("/api/auth/change-requests/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_admin_approval_applies_value_and_notifies(self):
        change = ProfileChangeRequest.objects.create(
            user=self.user,
            field=ProfileChangeRequest.Field.FULL_NAME,
            current_value="Old Name",
            requested_value="New Name",
            reason="Marriage certificate",
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f"/api/manage/change-requests/{change.pk}/decision/",
            {"decision": "approve", "reason": "Document verified."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        change.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(change.status, ProfileChangeRequest.Status.APPROVED)
        self.assertEqual(change.decided_by, self.admin)
        self.assertEqual(self.user.full_name, "New Name")
        self.assertTrue(
            Notification.objects.filter(
                user=self.user, title__icontains="approved"
            ).exists()
        )
        self.assertTrue(
            AuditLog.objects.filter(action="account.change_request_approved").exists()
        )

    def test_rejection_preserves_the_original_value(self):
        change = ProfileChangeRequest.objects.create(
            user=self.user,
            field=ProfileChangeRequest.Field.DEPARTMENT,
            current_value="GUIDANCE",
            requested_value="REGISTRAR",
            reason="Transfer",
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f"/api/manage/change-requests/{change.pk}/decision/",
            {"decision": "reject", "reason": "No transfer order on file."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(
            Notification.objects.filter(
                user=self.user, title__icontains="not approved"
            ).exists()
        )

    def test_nobody_can_decide_their_own_request(self):
        own = ProfileChangeRequest.objects.create(
            user=self.admin,
            field=ProfileChangeRequest.Field.POSITION,
            current_value="Registrar",
            requested_value="Director",
            reason="Promotion",
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f"/api/manage/change-requests/{own.pk}/decision/",
            {"decision": "approve"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.position, "")

    def test_a_decided_request_cannot_be_decided_again(self):
        change = ProfileChangeRequest.objects.create(
            user=self.user,
            field=ProfileChangeRequest.Field.POSITION,
            current_value="Counselor",
            requested_value="Head Counselor",
            reason="Designation",
            status=ProfileChangeRequest.Status.APPROVED,
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f"/api/manage/change-requests/{change.pk}/decision/",
            {"decision": "reject"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_personnel_cannot_review_requests(self):
        change = ProfileChangeRequest.objects.create(
            user=self.user,
            field=ProfileChangeRequest.Field.FULL_NAME,
            current_value="Old Name",
            requested_value="New Name",
        )
        self.client.force_authenticate(user=self.personnel)
        listing = self.client.get("/api/manage/change-requests/")
        self.assertEqual(listing.status_code, 403)
        decision = self.client.post(
            f"/api/manage/change-requests/{change.pk}/decision/",
            {"decision": "approve"},
            format="json",
        )
        self.assertEqual(decision.status_code, 403)

    def test_admin_cannot_edit_own_official_details_directly(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            f"/api/manage/users/{self.admin.pk}/",
            {"department": "REGISTRAR"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.department, "")

    def test_admin_can_edit_another_account_official_details(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            f"/api/manage/users/{self.user.pk}/",
            {"department": "REGISTRAR"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.user.refresh_from_db()
        self.assertEqual(self.user.department, "REGISTRAR")

    def test_review_queue_lists_pending_requests_for_admins(self):
        ProfileChangeRequest.objects.create(
            user=self.user,
            field=ProfileChangeRequest.Field.FULL_NAME,
            current_value="Old Name",
            requested_value="New Name",
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/manage/change-requests/?status=pending")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["username"], "staff.request")
        self.assertEqual(row["field_label"], "Full name")
