"""Email delivery: failure handling, configuration checks and recipient rules."""

import json
import os
import smtplib
import subprocess
import sys
from io import StringIO
from unittest.mock import patch

from django.conf import settings as django_settings
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient, APITestCase

from accounts.recovery import RECOVERY_RESPONSE, _send, send_recovery_email
from accounts.tests_recovery import EMAIL_OVERRIDES, make_user, verify_email
from audit.models import AuditLog

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
CONSOLE_BACKEND = "django.core.mail.backends.console.EmailBackend"


class SendFailureTests(TestCase):
    def test_authentication_failure_is_logged_without_secrets(self):
        failure = smtplib.SMTPAuthenticationError(535, b"bad credentials")
        with patch("accounts.recovery.send_mail", side_effect=failure):
            with self.assertLogs("accounts.recovery", level="ERROR") as logs:
                sent = _send("Reset your iCare password", "token=SECRET", "person@school.edu.ph")
        joined = "\n".join(logs.output)
        self.assertFalse(sent)
        self.assertIn("rejected the sender credentials", joined)
        self.assertNotIn("SECRET", joined)
        self.assertNotIn("person@school.edu.ph", joined)

    def test_connection_failure_is_reported(self):
        with patch("accounts.recovery.send_mail", side_effect=ConnectionRefusedError()):
            with self.assertLogs("accounts.recovery", level="ERROR") as logs:
                sent = _send("Subject", "Body", "person@school.edu.ph")
        self.assertFalse(sent)
        self.assertIn("could not be reached", "\n".join(logs.output))

    def test_backend_accepting_nothing_is_a_failure(self):
        with patch("accounts.recovery.send_mail", return_value=0):
            self.assertFalse(_send("Subject", "Body", "person@school.edu.ph"))

    def test_missing_recipient_is_a_failure(self):
        self.assertFalse(_send("Subject", "Body", ""))

    def test_unverified_address_is_never_mailed(self):
        user = make_user("staff.unverified.send", contact_email="typed@school.edu.ph")
        self.assertFalse(send_recovery_email(user, "raw-token"))


@override_settings(**EMAIL_OVERRIDES)
class RecoveryRequestDeliveryTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.staff = make_user("staff.delivery", contact_email="right@school.edu.ph")
        verify_email(self.staff, "right@school.edu.ph")

    def test_request_ignores_any_supplied_recipient(self):
        response = self.client.post(
            "/api/auth/recovery/request/",
            {"account_id": "staff.delivery", "email": "attacker@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["right@school.edu.ph"])

    def test_failed_delivery_stays_generic_and_is_audited(self):
        failure = smtplib.SMTPAuthenticationError(535, b"bad credentials")
        with patch("accounts.recovery.send_mail", side_effect=failure):
            response = self.client.post(
                "/api/auth/recovery/request/",
                {"account_id": "staff.delivery"},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["detail"], RECOVERY_RESPONSE)

        entry = AuditLog.objects.get(action="auth.recovery_requested")
        self.assertTrue(entry.metadata["eligible"])
        self.assertFalse(entry.metadata["accepted"])


@override_settings(EMAIL_BACKEND=CONSOLE_BACKEND, DEBUG=True)
class CheckEmailConsoleTests(TestCase):
    def test_console_mode_is_reported_as_development_only(self):
        out = StringIO()
        call_command("check_email", stdout=out, stderr=StringIO())
        self.assertIn("NOT delivered", out.getvalue())

    def test_test_send_refuses_to_claim_delivery_on_the_console(self):
        error = None
        out, err = StringIO(), StringIO()
        try:
            call_command("check_email", to="dest@example.com", stdout=out, stderr=err)
        except CommandError as exc:
            error = exc
        self.assertIsNotNone(error)
        self.assertIn("NOT delivered", str(error))


@override_settings(
    EMAIL_BACKEND=SMTP_BACKEND,
    EMAIL_HOST="smtp.gmail.com",
    EMAIL_HOST_USER="sender@gmail.com",
    EMAIL_HOST_PASSWORD="",
    DEFAULT_FROM_EMAIL="iCare <sender@gmail.com>",
    DEBUG=True,
)
class CheckEmailMissingCredentialTests(TestCase):
    def test_gmail_without_an_app_password_is_an_error(self):
        out, err = StringIO(), StringIO()
        with self.assertRaises(CommandError):
            call_command("check_email", stdout=out, stderr=err)
        self.assertIn("App Password", err.getvalue())


@override_settings(
    EMAIL_BACKEND=SMTP_BACKEND,
    EMAIL_HOST="smtp.gmail.com",
    EMAIL_HOST_USER="sender@gmail.com",
    EMAIL_HOST_PASSWORD="super-secret-app-password",
    DEFAULT_FROM_EMAIL="iCare <sender@gmail.com>",
    DEBUG=True,
)
class CheckEmailRedactionTests(TestCase):
    def test_password_is_never_printed_and_the_username_is_masked(self):
        out, err = StringIO(), StringIO()
        call_command("check_email", as_json=True, stdout=out, stderr=err)
        combined = out.getvalue() + err.getvalue()
        self.assertNotIn("super-secret-app-password", combined)
        self.assertIn("se***@gmail.com", combined)


@override_settings(
    EMAIL_BACKEND=SMTP_BACKEND,
    EMAIL_HOST="smtp.example.edu.ph",
    EMAIL_HOST_USER="sender@example.edu.ph",
    EMAIL_HOST_PASSWORD="secret",
    DEBUG=True,
)
class CheckEmailSendTests(TestCase):
    def test_a_successful_send_is_reported_as_accepted_not_delivered(self):
        out = StringIO()
        with patch(
            "accounts.management.commands.check_email._send", return_value=True
        ) as send:
            call_command("check_email", to="dest@example.com", stdout=out, stderr=StringIO())
        send.assert_called_once()
        subject, body, recipient = send.call_args.args
        self.assertTrue(subject)
        self.assertEqual(recipient, "dest@example.com")
        self.assertNotIn("secret", body)
        self.assertIn("accepted", out.getvalue())

    def test_a_refused_send_is_a_command_error(self):
        with patch(
            "accounts.management.commands.check_email._send", return_value=False
        ):
            with self.assertRaises(CommandError):
                call_command(
                    "check_email",
                    to="dest@example.com",
                    stdout=StringIO(),
                    stderr=StringIO(),
                )


@override_settings(**EMAIL_OVERRIDES)
class OrdinaryPasswordChangeNoticeTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user("staff.notice", contact_email="notice@school.edu.ph")
        verify_email(self.user, "notice@school.edu.ph")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def change_password(self):
        return self.client.post(
            "/api/auth/change-password/",
            {
                "current_password": "StrongPass!2026",
                "new_password": "Changed!2026Pass",
                "new_password_confirm": "Changed!2026Pass",
            },
            format="json",
        )

    def test_verified_address_receives_a_security_notice(self):
        response = self.change_password()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["notice@school.edu.ph"])
        self.assertIn("Account Settings", mail.outbox[0].body)
        self.assertIn("All existing sessions were signed out.", mail.outbox[0].body)

    def test_failed_notice_does_not_undo_the_password_change(self):
        failure = smtplib.SMTPAuthenticationError(535, b"bad credentials")
        with patch("accounts.recovery.send_mail", side_effect=failure):
            response = self.change_password()
        self.assertEqual(response.status_code, 200, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Changed!2026Pass"))

    def test_change_revokes_existing_access_tokens(self):
        login = APIClient().post(
            "/api/auth/login/",
            {"username": "staff.notice", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        old_access = login.data["access"]

        response = self.change_password()
        self.assertEqual(response.status_code, 200, response.data)

        probe = APIClient()
        probe.credentials(HTTP_AUTHORIZATION=f"Bearer {old_access}")
        denied = probe.get("/api/auth/me/")
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(
            getattr(denied.data.get("detail"), "code", None), "session_revoked"
        )


class SettingsSubprocessTestCase(TestCase):
    """Runs check_email in a subprocess so the settings import is fresh.

    That is what the running server sees. Empty overrides keep the developer's
    real backend/.env from leaking into the child process.
    """

    def run_check(self, **overrides):
        env = os.environ.copy()
        for name in (
            "EMAIL_BACKEND",
            "EMAIL_HOST",
            "EMAIL_HOST_USER",
            "EMAIL_HOST_PASSWORD",
            "EMAIL_PROVIDER",
            "DEFAULT_FROM_EMAIL",
            "FRONTEND_BASE_URL",
            "RESEND_API_KEY",
            "RESEND_FROM_EMAIL",
        ):
            # An empty value is still present, so load_dotenv(override=False)
            # cannot inject the developer's real backend/.env into the child.
            env[name] = ""
        env.update(overrides)
        return subprocess.run(
            [sys.executable, "manage.py", "check_email", "--json"],
            cwd=str(django_settings.BASE_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )


class ProviderSelectionTests(SettingsSubprocessTestCase):
    """EMAIL_PROVIDER chooses the transport; removed providers are rejected."""

    GMAIL = {
        "EMAIL_PROVIDER": "smtp",
        "EMAIL_HOST": "smtp.gmail.com",
        "EMAIL_PORT": "587",
        "EMAIL_USE_TLS": "True",
        "EMAIL_USE_SSL": "False",
        "EMAIL_HOST_USER": "icare.sender@gmail.com",
        "EMAIL_HOST_PASSWORD": "app-password-not-real",
        "DEFAULT_FROM_EMAIL": "iCare <icare.sender@gmail.com>",
    }

    def test_explicit_smtp_selects_the_configured_account(self):
        result = self.run_check(**self.GMAIL)
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads(result.stdout)
        self.assertEqual(config["provider"], "smtp")
        self.assertTrue(config["provider_explicit"])
        self.assertEqual(config["host"], "smtp.gmail.com")

    def test_leftover_resend_settings_are_rejected(self):
        result = self.run_check(RESEND_API_KEY="re_leftover_key", **self.GMAIL)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Resend is no longer supported", result.stderr)
        self.assertNotIn("re_leftover_key", result.stdout + result.stderr)

    def test_smtp_provider_requires_the_smtp_backend(self):
        result = self.run_check(
            EMAIL_PROVIDER="smtp",
            EMAIL_BACKEND=CONSOLE_BACKEND,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires the SMTP email backend", result.stderr)

    def test_unknown_provider_is_a_configuration_error(self):
        result = self.run_check(EMAIL_PROVIDER="mailgun")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("EMAIL_PROVIDER must be one of", result.stderr)

    def test_gmail_without_an_app_password_is_a_configuration_error(self):
        values = dict(self.GMAIL)
        values["EMAIL_HOST_PASSWORD"] = ""
        result = self.run_check(**values)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("App Password", result.stderr)

    def test_gmail_from_must_match_the_signed_in_account(self):
        values = dict(self.GMAIL)
        values["DEFAULT_FROM_EMAIL"] = "iCare <no-reply@icare.example>"
        result = self.run_check(**values)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DEFAULT_FROM_EMAIL", result.stderr)
        self.assertIn("icare.sender@gmail.com", result.stderr)
