"""Staff invitations: creation, delivery, expiry, resend, revoke, activation.

The tests use the locmem mail backend and generous throttle rates, so the flow
itself is what is checked. One test throttles to prove the limit is real.
"""

import re
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import Notification, Role, StaffInvitation, User
from accounts.invitations import hash_token
from accounts.throttles import InvitationAcceptThrottle

VALID_PASSWORD = "Str0ng-Passphrase!26"


def make_user(username, role=Role.PERSONNEL, password="StrongPass!2026", **extra):
    return User.objects.create_user(
        username=username,
        password=password,
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


def token_from(message):
    match = re.search(r"/staff-invitation\?token=([A-Za-z0-9_\-]+)", message.body)
    return match.group(1) if match else ""


INVITATION_OVERRIDES = {
    "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
    "STAFF_INVITATION_TTL_DAYS": 7,
    "DEFAULT_THROTTLE_RATES": {
        "anon": "10000/min",
        "user": "10000/min",
        "auth": "10000/min",
        "recovery_account": "1000/hour",
        "recovery_ip": "1000/hour",
        "recovery_confirm": "1000/hour",
        "recovery_check": "1000/hour",
        "email_verify": "1000/hour",
        "invitation_check": "1000/hour",
        "invitation_accept": "1000/hour",
    },
}


@override_settings(**INVITATION_OVERRIDES)
class StaffInvitationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = make_user(
            "admin.invite", role=Role.ADMIN, full_name="Ada Admin"
        )
        self.admin.is_staff = True
        self.admin.save(update_fields=["is_staff"])
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        # Anyone opening the invitation link has no session.
        self.guest = APIClient()

    def create_staff(self, **overrides):
        payload = {
            "full_name": "Nina Personnel",
            "role": "personnel",
            "department": "GUIDANCE",
            "position": "Counselor",
            "contact_email": "nina@school.edu.ph",
        }
        payload.update(overrides)
        return self.client.post("/api/manage/users/", payload, format="json")

    def invitee(self, email="nina@school.edu.ph"):
        return User.objects.get(contact_email=email)

    def activate(self, raw_token, password=VALID_PASSWORD, confirm=None):
        return self.guest.post(
            "/api/auth/invitation/accept/",
            {
                "token": raw_token,
                "new_password": password,
                "new_password_confirm": confirm if confirm is not None else password,
            },
            format="json",
        )

    # --- creation ---------------------------------------------------------

    def test_admin_creates_an_inactive_account_and_an_email_goes_out(self):
        response = self.create_staff()

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["invitation_sent"])
        user = self.invitee()
        self.assertFalse(user.is_active)
        # No password exists that an administrator could know.
        self.assertFalse(user.has_usable_password())
        self.assertTrue(user.must_change_password is False)
        self.assertTrue(user.username.startswith("STF-"))
        self.assertEqual(user.role, Role.PERSONNEL)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["nina@school.edu.ph"])
        raw = token_from(mail.outbox[0])
        self.assertTrue(raw)
        invitation = StaffInvitation.objects.get(user=user)
        self.assertEqual(invitation.token_hash, hash_token(raw))
        self.assertNotEqual(invitation.token_hash, raw)
        self.assertIsNotNone(invitation.sent_at)

    def test_email_is_required(self):
        response = self.create_staff(contact_email="")
        self.assertEqual(response.status_code, 400)
        self.assertIn("contact_email", response.data)
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_email_is_rejected(self):
        response = self.create_staff(contact_email="not-an-address")
        self.assertEqual(response.status_code, 400)
        self.assertIn("contact_email", response.data)

    def test_duplicate_email_is_rejected(self):
        self.create_staff()
        response = self.create_staff()
        self.assertEqual(response.status_code, 400)
        self.assertIn("already belongs", str(response.data["contact_email"]))
        self.assertEqual(User.objects.filter(contact_email="nina@school.edu.ph").count(), 1)

    def test_delivery_failure_keeps_the_account_and_reports_it(self):
        with patch("accounts.invitations._send", return_value=False):
            response = self.create_staff()

        self.assertEqual(response.status_code, 502)
        self.assertFalse(response.data["invitation_sent"])
        self.assertIn("could not be delivered", response.data["detail"])
        user = self.invitee()
        self.assertFalse(user.is_active)
        invitation = StaffInvitation.objects.get(user=user)
        self.assertIsNone(invitation.sent_at)
        # No second account is needed: the same account can be resent to.
        self.assertEqual(User.objects.filter(contact_email="nina@school.edu.ph").count(), 1)

    def test_non_admin_cannot_create_staff(self):
        staff = make_user("staff.only", role=Role.PERSONNEL)
        self.client.force_authenticate(staff)
        response = self.create_staff(contact_email="other@school.edu.ph")
        self.assertEqual(response.status_code, 403)

    # --- pending account cannot sign in ----------------------------------

    def test_pending_account_cannot_log_in(self):
        self.create_staff()
        response = self.guest.post(
            "/api/auth/login/",
            {"username": self.invitee().username, "password": ""},
            format="json",
        )
        # Inactive: refused by Django's backend, never a token.
        self.assertIn(response.status_code, (400, 401))
        self.assertNotIn("access", response.data)

    # --- opening the link ------------------------------------------------

    def test_checking_the_link_activates_nothing(self):
        self.create_staff()
        raw = token_from(mail.outbox[0])

        response = self.guest.get(f"/api/auth/invitation/?token={raw}")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["valid"])
        self.assertEqual(response.data["full_name"], "Nina Personnel")
        self.assertEqual(response.data["role_label"], "Department Personnel")
        # Nothing sensitive is exposed for the page to render.
        for field in ("password", "token", "email", "contact_email", "is_active"):
            self.assertNotIn(field, response.data)
        self.assertFalse(self.invitee().is_active)

    def test_unknown_link_is_reported(self):
        response = self.guest.get("/api/auth/invitation/?token=not-a-real-token")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["valid"])

    def test_expired_link_is_reported_with_a_clear_message(self):
        self.create_staff()
        raw = token_from(mail.outbox[0])
        StaffInvitation.objects.filter(user=self.invitee()).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )

        check = self.guest.get(f"/api/auth/invitation/?token={raw}")
        self.assertEqual(check.status_code, 400)
        self.assertIn("expired", check.data["message"].lower())

        attempt = self.activate(raw)
        self.assertEqual(attempt.status_code, 400)
        self.assertIn("expired", str(attempt.data).lower())
        self.assertFalse(self.invitee().is_active)

    # --- activation ------------------------------------------------------

    def test_activation_sets_the_password_and_notifies_admins(self):
        other_admin = make_user("admin.two", role=Role.ADMIN)
        self.create_staff()
        raw = token_from(mail.outbox[0])

        response = self.activate(raw)

        self.assertEqual(response.status_code, 200, response.data)
        user = self.invitee()
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password(VALID_PASSWORD))
        self.assertIsNotNone(user.contact_email_verified_at)
        invitation = StaffInvitation.objects.get(user=user)
        self.assertIsNotNone(invitation.used_at)

        notices = Notification.objects.filter(kind=Notification.Kind.STAFF_ACTIVATED)
        self.assertEqual(notices.count(), 2)  # one per administrator
        self.assertEqual(set(notices.values_list("user_id", flat=True)), {
            self.admin.pk,
            other_admin.pk,
        })
        self.assertIn("Nina Personnel", notices.first().title)

        # The new staff member can sign in normally.
        login = self.guest.post(
            "/api/auth/login/",
            {"username": user.username, "password": VALID_PASSWORD},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        self.assertIn("access", login.data)

    def test_link_cannot_be_used_twice(self):
        self.create_staff()
        raw = token_from(mail.outbox[0])
        self.assertEqual(self.activate(raw).status_code, 200)

        again = self.activate(raw, password="An0ther-Str0ng!Pass")
        self.assertEqual(again.status_code, 400)
        self.assertIn("already been used", str(again.data).lower())
        # The original password is untouched.
        self.assertTrue(self.invitee().check_password(VALID_PASSWORD))

    def test_activation_does_not_notify_twice(self):
        self.create_staff()
        raw = token_from(mail.outbox[0])
        self.activate(raw)
        self.activate(raw)
        self.assertEqual(
            Notification.objects.filter(kind=Notification.Kind.STAFF_ACTIVATED).count(),
            1,
        )

    def test_weak_or_mismatched_passwords_are_rejected(self):
        self.create_staff()
        raw = token_from(mail.outbox[0])

        weak = self.activate(raw, password="short")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("new_password", weak.data)
        self.assertFalse(self.invitee().is_active)

        mismatch = self.activate(raw, password=VALID_PASSWORD, confirm=VALID_PASSWORD + "x")
        self.assertEqual(mismatch.status_code, 400)
        self.assertIn("new_password_confirm", mismatch.data)
        self.assertFalse(self.invitee().is_active)

    # --- resend and revoke ----------------------------------------------

    def test_resending_replaces_the_previous_link(self):
        self.create_staff()
        first = token_from(mail.outbox[0])

        response = self.client.post(f"/api/manage/users/{self.invitee().pk}/invitation/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(mail.outbox), 2)
        second = token_from(mail.outbox[1])
        self.assertNotEqual(first, second)

        self.assertEqual(
            StaffInvitation.objects.filter(
                user=self.invitee(), used_at__isnull=True, revoked_at__isnull=True
            ).count(),
            1,
        )
        self.assertEqual(self.activate(first).status_code, 400)
        self.assertEqual(self.activate(second).status_code, 200)

    def test_admin_can_cancel_an_invitation_and_resend_later(self):
        self.create_staff()
        raw = token_from(mail.outbox[0])

        response = self.client.delete(f"/api/manage/users/{self.invitee().pk}/invitation/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.activate(raw).status_code, 400)
        self.assertFalse(self.invitee().is_active)

        again = self.client.post(f"/api/manage/users/{self.invitee().pk}/invitation/")
        self.assertEqual(again.status_code, 200)
        new_raw = token_from(mail.outbox[-1])
        self.assertEqual(self.activate(new_raw).status_code, 200)

    def test_staff_list_reports_a_cancelled_invitation(self):
        self.create_staff()
        user = self.invitee()

        response = self.client.delete(f"/api/manage/users/{user.pk}/invitation/")
        self.assertEqual(response.status_code, 200, response.data)

        # Cancelling revokes the link but does not give the account a password,
        # so the account is still "never activated". The row must nevertheless
        # report the invitation as cancelled rather than still pending.
        listing = self.client.get("/api/manage/users/?scope=staff")
        self.assertEqual(listing.status_code, 200, listing.data)
        row = next(item for item in listing.data["results"] if item["id"] == user.pk)
        self.assertTrue(row["is_pending"])
        self.assertEqual(row["invitation"]["status"], "revoked")
        self.assertFalse(row["is_active"])

    def test_active_accounts_do_not_get_invitations(self):
        active = make_user(
            "staff.active", role=Role.PERSONNEL, contact_email="active@school.edu.ph"
        )
        response = self.client.post(f"/api/manage/users/{active.pk}/invitation/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("already active", response.data["detail"])

    def test_staff_list_shows_the_pending_state(self):
        self.create_staff()
        response = self.client.get("/api/manage/users/?scope=staff")
        self.assertEqual(response.status_code, 200)
        row = next(
            item for item in response.data["results"] if item["username"].startswith("STF-")
        )
        self.assertTrue(row["is_pending"])
        self.assertEqual(row["invitation"]["status"], "pending")
        self.assertFalse(row["is_active"])

    def test_changing_the_email_cancels_the_pending_link(self):
        self.create_staff()
        raw = token_from(mail.outbox[0])
        user = self.invitee()

        response = self.client.patch(
            f"/api/manage/users/{user.pk}/",
            {"contact_email": "nina.new@school.edu.ph"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.activate(raw).status_code, 400)


@override_settings(**INVITATION_OVERRIDES)
class InvitationThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = make_user("admin.throttle", role=Role.ADMIN)
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        self.client.post(
            "/api/manage/users/",
            {
                "full_name": "Throttle Person",
                "role": "personnel",
                "department": "GUIDANCE",
                "contact_email": "throttle@school.edu.ph",
            },
            format="json",
        )
        self.raw = token_from(mail.outbox[0])

    def test_repeated_password_attempts_are_throttled(self):
        # override_settings cannot change a throttle class that read its rate at
        # import, so the class is patched for this test, as in the recovery tests.
        rates = patch.object(
            InvitationAcceptThrottle, "THROTTLE_RATES", {"invitation_accept": "2/hour"}
        )
        rates.start()
        self.addCleanup(rates.stop)
        cache.clear()

        def attempt():
            return self.client.post(
                "/api/auth/invitation/accept/",
                {
                    "token": self.raw,
                    "new_password": "short",
                    "new_password_confirm": "short",
                },
                format="json",
            )

        self.assertEqual(attempt().status_code, 400)
        self.assertEqual(attempt().status_code, 400)
        self.assertEqual(attempt().status_code, 429)
