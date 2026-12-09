"""Staff/administrator email recovery and verified recovery addresses.

These tests deliberately run with the locmem email backend and generous throttle
rates so the flow itself is what is being checked. A separate test class sets a
one-request rate to prove the limit is real.
"""

import re
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Notification, PasswordRecoveryToken, Role, User
from accounts.recovery import RECOVERY_RESPONSE, hash_token
from accounts.throttles import RecoveryAccountThrottle
from audit.models import AuditLog
from sis.models import StudentRecord


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password=extra.pop("password", "StrongPass!2026"),
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


def verify_email(user, email):
    user.contact_email = email
    user.contact_email_verified_at = timezone.now()
    user.save(update_fields=["contact_email", "contact_email_verified_at"])


def token_from(message):
    match = re.search(r"token=([A-Za-z0-9_\-]+)", message.body)
    return match.group(1) if match else ""


EMAIL_OVERRIDES = {
    "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
    "DEFAULT_THROTTLE_RATES": {
        "anon": "10000/min",
        "user": "10000/min",
        "auth": "10000/min",
        "recovery_account": "1000/hour",
        "recovery_ip": "1000/hour",
        "recovery_confirm": "1000/hour",
        "email_verify": "1000/hour",
    },
}


@override_settings(**EMAIL_OVERRIDES)
class StaffEmailRecoveryTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.staff = make_user(
            "staff.recover", role=Role.PERSONNEL, contact_email="staff@school.edu.ph"
        )
        verify_email(self.staff, "staff@school.edu.ph")
        self.client = APIClient()

    def request_link(self, account_id="staff.recover"):
        return self.client.post(
            "/api/auth/recovery/request/", {"account_id": account_id}, format="json"
        )

    def test_verified_staff_receive_one_link_and_a_generic_answer(self):
        response = self.request_link()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["detail"], RECOVERY_RESPONSE)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["staff@school.edu.ph"])
        raw = token_from(mail.outbox[0])
        self.assertTrue(raw)

        stored = PasswordRecoveryToken.objects.get(user=self.staff)
        self.assertEqual(stored.token_hash, hash_token(raw))
        self.assertNotEqual(stored.token_hash, raw)
        self.assertIsNone(stored.used_at)

        entry = AuditLog.objects.get(action="auth.recovery_requested")
        self.assertEqual(entry.category, "security")
        self.assertNotIn(raw, str(entry.metadata))

    def test_every_non_eligible_request_gets_the_same_answer_and_no_mail(self):
        student_record = StudentRecord.objects.create(
            student_id="2023-00999", full_name="Student Recovery"
        )
        student = make_user(
            "2023-00999", role=Role.STUDENT, student_record=student_record
        )
        verify_email(student, "student@school.edu.ph")

        unverified = make_user("staff.unverified", contact_email="not-trusted@school.edu.ph")
        deleted = make_user("staff.deleted", contact_email="gone@school.edu.ph")
        verify_email(deleted, "gone@school.edu.ph")
        deleted.deleted_at = timezone.now()
        deleted.is_active = False
        deleted.save(update_fields=["deleted_at", "is_active"])

        for account_id in ["2023-00999", "staff.unverified", "staff.deleted", "nobody.here"]:
            response = self.request_link(account_id)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["detail"], RECOVERY_RESPONSE)

        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(PasswordRecoveryToken.objects.exists())

    def test_the_reset_page_can_check_a_link_without_spending_it(self):
        self.request_link()
        raw = token_from(mail.outbox[0])

        response = self.client.get(f"/api/auth/recovery/check/?token={raw}")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["valid"])
        self.assertIn("expires_at", response.data)

        # Checking is a read: the link still works afterwards.
        confirm = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(confirm.status_code, 200, confirm.data)

    def test_a_used_expired_or_unknown_link_is_reported_as_invalid(self):
        self.request_link()
        raw = token_from(mail.outbox[0])
        self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertFalse(
            self.client.get(f"/api/auth/recovery/check/?token={raw}").data["valid"]
        )

        self.request_link()
        expired = token_from(mail.outbox[2])
        PasswordRecoveryToken.objects.filter(user=self.staff).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        self.assertFalse(
            self.client.get(f"/api/auth/recovery/check/?token={expired}").data["valid"]
        )

        self.assertFalse(
            self.client.get("/api/auth/recovery/check/?token=not-a-token").data["valid"]
        )
        self.assertFalse(self.client.get("/api/auth/recovery/check/").data["valid"])

    def test_confirm_sets_the_password_consumes_the_token_and_ends_sessions(self):
        RefreshToken.for_user(self.staff)  # an existing signed-in device
        self.request_link()
        raw = token_from(mail.outbox[0])

        response = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password("Recovered!2026Pass"))
        self.assertFalse(self.staff.must_change_password)
        self.assertIsNotNone(PasswordRecoveryToken.objects.get().used_at)
        self.assertTrue(BlacklistedToken.objects.filter(token__user=self.staff).exists())
        self.assertTrue(
            Notification.objects.filter(
                user=self.staff, kind=Notification.Kind.SECURITY_ALERT
            ).exists()
        )
        self.assertTrue(AuditLog.objects.filter(action="auth.password_reset_email").exists())
        self.assertEqual(len(mail.outbox), 2)  # recovery + password-changed notice
        self.assertEqual(mail.outbox[1].to, ["staff@school.edu.ph"])

        replay = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Another!2026Pass",
                "new_password_confirm": "Another!2026Pass",
            },
            format="json",
        )
        self.assertEqual(replay.status_code, 400)
        self.assertIn("token", replay.data)

        old = self.client.post(
            "/api/auth/login/",
            {"username": "staff.recover", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(old.status_code, 401)
        new = self.client.post(
            "/api/auth/login/",
            {"username": "staff.recover", "password": "Recovered!2026Pass"},
            format="json",
        )
        self.assertEqual(new.status_code, 200)

    def test_reset_does_not_sign_in_and_ends_existing_access_tokens(self):
        login = self.client.post(
            "/api/auth/login/",
            {"username": "staff.recover", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        old_access = login.data["access"]

        self.request_link()
        raw = token_from(mail.outbox[0])
        confirm = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(confirm.status_code, 200, confirm.data)
        # No tokens are returned: resetting a password is not signing in.
        self.assertNotIn("access", confirm.data)
        self.assertNotIn("refresh", confirm.data)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {old_access}")
        denied = self.client.get("/api/auth/me/")
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(
            getattr(denied.data.get("detail"), "code", None), "session_revoked"
        )
        self.client.credentials()

    def test_weak_or_mismatched_passwords_do_not_consume_the_link(self):
        self.request_link()
        raw = token_from(mail.outbox[0])

        weak = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "short",
                "new_password_confirm": "short",
            },
            format="json",
        )
        self.assertEqual(weak.status_code, 400)

        mismatch = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Different!2026Pass",
            },
            format="json",
        )
        self.assertEqual(mismatch.status_code, 400)

        token = PasswordRecoveryToken.objects.get(user=self.staff)
        self.assertIsNone(token.used_at)
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password("StrongPass!2026"))

        accepted = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)

    def test_account_disabled_after_the_link_is_sent_cannot_reset(self):
        self.request_link()
        raw = token_from(mail.outbox[0])
        self.staff.is_active = False
        self.staff.save(update_fields=["is_active"])

        response = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password("StrongPass!2026"))

    def test_expired_link_is_refused(self):
        self.request_link()
        raw = token_from(mail.outbox[0])
        PasswordRecoveryToken.objects.update(expires_at=timezone.now() - timedelta(minutes=1))

        response = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password("StrongPass!2026"))

    def test_a_new_request_invalidates_the_previous_link(self):
        self.request_link()
        first = token_from(mail.outbox[0])
        self.request_link()
        second = token_from(mail.outbox[1])

        old = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": first,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(old.status_code, 400)

        current = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": second,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(current.status_code, 200, current.data)

    def test_link_stops_working_after_an_ordinary_password_change(self):
        self.request_link()
        raw = token_from(mail.outbox[0])

        self.client.force_authenticate(user=self.staff)
        changed = self.client.post(
            "/api/auth/change-password/",
            {
                "current_password": "StrongPass!2026",
                "new_password": "Changed!2026Pass",
                "new_password_confirm": "Changed!2026Pass",
            },
            format="json",
        )
        self.assertEqual(changed.status_code, 200, changed.data)
        self.client.force_authenticate(user=None)

        stale = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "Recovered!2026Pass",
                "new_password_confirm": "Recovered!2026Pass",
            },
            format="json",
        )
        self.assertEqual(stale.status_code, 400)

    def test_administrator_recovers_through_the_same_email_flow(self):
        admin = make_user(
            "admin.recover",
            role=Role.ADMIN,
            contact_email="admin@school.edu.ph",
        )
        admin.is_staff = True
        admin.is_superuser = True
        admin.save(update_fields=["is_staff", "is_superuser"])
        verify_email(admin, "admin@school.edu.ph")

        response = self.request_link("admin.recover")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mail.outbox[0].to, ["admin@school.edu.ph"])
        raw = token_from(mail.outbox[0])

        confirm = self.client.post(
            "/api/auth/recovery/confirm/",
            {
                "token": raw,
                "new_password": "AdminNew!2026",
                "new_password_confirm": "AdminNew!2026",
            },
            format="json",
        )
        self.assertEqual(confirm.status_code, 200, confirm.data)
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("AdminNew!2026"))


@override_settings(**EMAIL_OVERRIDES)
class RecoveryEmailVerificationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.staff = make_user("staff.email", department="GUIDANCE")
        verify_email(self.staff, "old@school.edu.ph")
        self.client = APIClient()
        self.client.force_authenticate(user=self.staff)

    def start_change(self, email="new@school.edu.ph"):
        return self.client.post(
            "/api/auth/email/change/", {"email": email}, format="json"
        )

    def test_changing_the_email_requires_authentication(self):
        self.client.force_authenticate(user=None)
        response = self.start_change()
        self.assertEqual(response.status_code, 401)

    def test_new_address_is_pending_until_verified_and_old_address_recovers(self):
        response = self.start_change()
        self.assertEqual(response.status_code, 200, response.data)
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.pending_email, "new@school.edu.ph")
        self.assertEqual(self.staff.contact_email, "old@school.edu.ph")
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("new@school.edu.ph", mail.outbox[0].to)
        self.assertEqual(mail.outbox[1].to, ["old@school.edu.ph"])  # change notice

        verification_token = token_from(mail.outbox[0])

        # The old verified address is still the recovery destination.
        mail.outbox.clear()
        self.client.force_authenticate(user=None)
        recovery = self.client.post(
            "/api/auth/recovery/request/", {"account_id": "staff.email"}, format="json"
        )
        self.assertEqual(recovery.status_code, 200)
        self.assertEqual(mail.outbox[0].to, ["old@school.edu.ph"])
        mail.outbox.clear()

        # The link works without a session and moves the address over.
        verified = self.client.post(
            "/api/auth/email/verify/", {"token": verification_token}, format="json"
        )
        self.assertEqual(verified.status_code, 200, verified.data)
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.contact_email, "new@school.edu.ph")
        self.assertIsNotNone(self.staff.contact_email_verified_at)
        self.assertEqual(self.staff.pending_email, "")

        renewed = self.client.post(
            "/api/auth/recovery/request/", {"account_id": "staff.email"}, format="json"
        )
        self.assertEqual(renewed.status_code, 200)
        destinations = [message.to[0] for message in mail.outbox]
        self.assertIn("new@school.edu.ph", destinations)
        # The old address was told the recovery address actually changed.
        changed_notice = next(
            message
            for message in mail.outbox
            if message.subject == "Your iCare recovery email was changed"
        )
        self.assertEqual(changed_notice.to, ["old@school.edu.ph"])
        self.assertIn("new@school.edu.ph", changed_notice.body)
        self.assertNotIn(verification_token, changed_notice.body)

        # Verification links are single-use.
        replay = self.client.post(
            "/api/auth/email/verify/", {"token": verification_token}, format="json"
        )
        self.assertEqual(replay.status_code, 400)

    def test_invalid_verification_token_is_refused(self):
        response = self.client.post(
            "/api/auth/email/verify/", {"token": "not-a-real-token"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("invalid", response.data["detail"].lower())

    def test_expired_verification_token_is_refused(self):
        self.start_change()
        token = token_from(mail.outbox[0])
        self.staff.pending_email_expires_at = timezone.now() - timedelta(minutes=1)
        self.staff.save(update_fields=["pending_email_expires_at"])

        response = self.client.post(
            "/api/auth/email/verify/", {"token": token}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.contact_email, "old@school.edu.ph")

    def test_a_new_request_invalidates_the_previous_verification_link(self):
        self.start_change("first@school.edu.ph")
        first = token_from(mail.outbox[0])
        self.start_change("second@school.edu.ph")
        second = token_from(mail.outbox[2])

        stale = self.client.post(
            "/api/auth/email/verify/", {"token": first}, format="json"
        )
        self.assertEqual(stale.status_code, 400)

        accepted = self.client.post(
            "/api/auth/email/verify/", {"token": second}, format="json"
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.contact_email, "second@school.edu.ph")

    def test_disabled_account_cannot_confirm_a_pending_email(self):
        self.start_change()
        token = token_from(mail.outbox[0])
        self.staff.is_active = False
        self.staff.save(update_fields=["is_active"])

        response = self.client.post(
            "/api/auth/email/verify/", {"token": token}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("not active", response.data["detail"].lower())
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.contact_email, "old@school.edu.ph")

    def test_delivery_failure_is_not_reported_as_success(self):
        with patch("accounts.recovery.send_mail", side_effect=RuntimeError("smtp down")):
            response = self.start_change()
        self.assertEqual(response.status_code, 502)
        self.assertIn("could not be sent", response.data["detail"])
        self.staff.refresh_from_db()
        # The address is forgotten so the Account page cannot claim a message
        # is on its way when the provider refused delivery.
        self.assertEqual(self.staff.pending_email, "")
        self.assertEqual(self.staff.contact_email, "old@school.edu.ph")

    def test_administrator_typed_email_does_not_become_verified(self):
        admin = make_user("admin.people", role=Role.ADMIN)
        admin.is_staff = True
        admin.save(update_fields=["is_staff"])
        self.client.force_authenticate(user=admin)

        response = self.client.patch(
            f"/api/manage/users/{self.staff.pk}/",
            {"contact_email": "typed-by-admin@school.edu.ph"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.contact_email, "typed-by-admin@school.edu.ph")
        self.assertIsNone(self.staff.contact_email_verified_at)

        self.client.force_authenticate(user=None)
        mail.outbox.clear()
        self.client.post(
            "/api/auth/recovery/request/", {"account_id": "staff.email"}, format="json"
        )
        self.assertEqual(len(mail.outbox), 0)


@override_settings(**EMAIL_OVERRIDES)
class SuperuserPasswordGateTests(APITestCase):
    def test_must_change_password_applies_to_a_superuser_token(self):
        admin = make_user("admin.gate", role=Role.ADMIN)
        admin.is_staff = True
        admin.is_superuser = True
        admin.must_change_password = True
        admin.save(update_fields=["is_staff", "is_superuser", "must_change_password"])

        login = self.client.post(
            "/api/auth/login/",
            {"username": "admin.gate", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        blocked = client.get("/api/reports/staff/")
        self.assertEqual(blocked.status_code, 401)
        self.assertEqual(
            getattr(blocked.data.get("detail"), "code", None), "password_change_required"
        )


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_THROTTLE_RATES={
        "recovery_account": "1/hour",
        "recovery_ip": "100/hour",
    },
)
class RecoveryRateLimitTests(APITestCase):
    def setUp(self):
        cache.clear()
        # SimpleRateThrottle binds its rates at import time, so override_settings
        # alone cannot change them; patch the class for this test.
        self.rates = patch.object(
            RecoveryAccountThrottle,
            "THROTTLE_RATES",
            {"recovery_account": "1/hour", "recovery_ip": "100/hour"},
        )
        self.rates.start()
        self.addCleanup(self.rates.stop)
        self.staff = make_user("staff.rate", role=Role.PERSONNEL)
        verify_email(self.staff, "rate@school.edu.ph")

    def test_the_same_account_id_is_delayed_after_its_limit(self):
        first = self.client.post(
            "/api/auth/recovery/request/", {"account_id": "staff.rate"}, format="json"
        )
        self.assertEqual(first.status_code, 200)
        second = self.client.post(
            "/api/auth/recovery/request/", {"account_id": "staff.rate"}, format="json"
        )
        self.assertEqual(second.status_code, 429)

        # The window is time-based; a different account is not locked out.
        other = make_user("staff.other.rate", role=Role.PERSONNEL)
        verify_email(other, "other@school.edu.ph")
        third = self.client.post(
            "/api/auth/recovery/request/", {"account_id": "staff.other.rate"}, format="json"
        )
        self.assertEqual(third.status_code, 200)
