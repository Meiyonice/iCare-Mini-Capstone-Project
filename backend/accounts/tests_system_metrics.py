"""System metrics and database backup: measured values, no secrets, no paths."""

import json
import sqlite3
import time
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts import system_metrics
from accounts.models import Role, User
from audit.models import AuditCategory, AuditLog

METRICS_URL = "/api/system/metrics/"

# The test machine's real disk may be nearly full, which is a real warning the
# page should show. Tests that check something else disable the disk thresholds.
NO_DISK_LIMIT = {"STORAGE_WARNING_PERCENT": 100.0, "STORAGE_ERROR_PERCENT": 100.0}


def payload_text(data):
    return json.dumps(data, default=str)

CONSOLE_EMAIL = {
    "EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend",
    "EMAIL_PROVIDER": "console",
}

# A complete SMTP configuration. The tests below never let a real connection
# run: they check the cached and background paths only.
SMTP_COMPLETE = {
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "EMAIL_PROVIDER": "smtp",
    "EMAIL_HOST": "smtp.example.test",
    "EMAIL_HOST_USER": "sender@example.test",
    "EMAIL_HOST_PASSWORD": "secret-app-password",
    "EMAIL_USE_TLS": True,
    "EMAIL_USE_SSL": False,
}

CACHED_MAIL = {
    "status": "operational",
    "summary": "Delivering",
    "detail": "The login was accepted by SMTP server with TLS. No test message was sent.",
    "delivery": "smtp",
    "provider": "smtp",
    "service": "SMTP server",
}


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


@override_settings(DEPLOYMENT_ENV="development", **CONSOLE_EMAIL)
class SystemMetricsTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = make_user("admin.metrics", role=Role.ADMIN, department="DEANS")
        self.staff = make_user("staff.metrics", department="GUIDANCE")

    def get_metrics(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(METRICS_URL)
        self.assertEqual(response.status_code, 200)
        return response.data

    def test_only_an_administrator_may_read_metrics(self):
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get(METRICS_URL).status_code, 403)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(METRICS_URL).status_code, 401)

    def test_the_payload_has_every_section_the_page_shows(self):
        data = self.get_metrics()
        for key in (
            "generated_at",
            "environment",
            "health",
            "counts",
            "activity_24h",
            "security",
            "storage",
            "database",
            "backup",
            "runtime",
        ):
            self.assertIn(key, data)
        ids = {check["id"] for check in data["health"]}
        self.assertEqual(ids, {"api", "database", "email", "storage", "backup"})
        for check in data["health"]:
            self.assertIn(check["status"], {"operational", "warning", "error"})
            self.assertIn("checked_at", check)
            self.assertTrue(check["detail"])

    def test_each_request_reports_a_new_measurement_time(self):
        first = self.get_metrics()["generated_at"]
        second = self.get_metrics()["generated_at"]
        self.assertGreater(second, first)

    def test_evidence_storage_is_measured_from_the_media_folder(self):
        with self.subTest("a real file changes the reported size"):
            import tempfile

            with tempfile.TemporaryDirectory() as folder:
                Path(folder, "evidence.bin").write_bytes(b"x" * 2048)
                with override_settings(MEDIA_ROOT=folder, **NO_DISK_LIMIT):
                    data = self.get_metrics()
        self.assertEqual(data["storage"]["evidence"]["files"], 1)
        self.assertGreaterEqual(data["storage"]["evidence"]["size_bytes"], 2048)
        self.assertTrue(data["storage"]["evidence"]["writable"])
        self.assertEqual(data["storage"]["status"], "operational")

    def test_a_missing_evidence_folder_is_an_error(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            missing = str(Path(folder, "missing", "media"))
            with override_settings(MEDIA_ROOT=missing):
                data = self.get_metrics()
        self.assertFalse(data["storage"]["evidence"]["exists"])
        self.assertEqual(data["storage"]["status"], "error")
        self.assertTrue(data["storage"]["warnings"])

    @override_settings(**SMTP_COMPLETE)
    def test_the_first_mail_check_never_waits_for_the_server(self):
        with patch(
            "accounts.system_metrics._start_email_refresh", return_value=True
        ) as starter:
            started = time.monotonic()
            data = self.get_metrics()
            elapsed = time.monotonic() - started
        email = next(check for check in data["health"] if check["id"] == "email")
        self.assertEqual(email["status"], "checking")
        self.assertEqual(email["summary"], "Checking")
        self.assertIsNone(email["checked_at"])
        self.assertTrue(email["checking"])
        self.assertLess(elapsed, 2.0)
        starter.assert_called_once()

    @override_settings(**SMTP_COMPLETE)
    def test_a_fresh_cached_result_is_used_without_a_new_check(self):
        now = timezone.now()
        cache.set(
            system_metrics.EMAIL_CACHE_KEY, {**CACHED_MAIL, "checked_at": now}, 60
        )
        with patch("accounts.system_metrics._start_email_refresh") as starter:
            data = self.get_metrics()
        email = next(check for check in data["health"] if check["id"] == "email")
        self.assertEqual(email["status"], "operational")
        self.assertFalse(email["checking"])
        self.assertFalse(email["stale"])
        self.assertEqual(email["checked_at"], now)
        starter.assert_not_called()

    @override_settings(**SMTP_COMPLETE)
    def test_an_old_result_is_served_at_once_while_it_refreshes(self):
        old = timezone.now() - timedelta(minutes=30)
        cache.set(
            system_metrics.EMAIL_CACHE_KEY, {**CACHED_MAIL, "checked_at": old}, 86400
        )
        with patch(
            "accounts.system_metrics._start_email_refresh", return_value=True
        ) as starter:
            started = time.monotonic()
            data = self.get_metrics()
            elapsed = time.monotonic() - started
        email = next(check for check in data["health"] if check["id"] == "email")
        self.assertEqual(email["status"], "operational")
        self.assertEqual(email["checked_at"], old)
        self.assertTrue(email["checking"])
        self.assertTrue(email["stale"])
        self.assertIn("Re-checking now", email["detail"])
        self.assertLess(elapsed, 2.0)
        starter.assert_called_once()

    def test_the_console_mail_sender_is_a_warning_not_a_success(self):
        data = self.get_metrics()
        email = next(check for check in data["health"] if check["id"] == "email")
        self.assertEqual(email["status"], "warning")
        self.assertIn("not delivered", email["detail"])

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_PROVIDER="smtp",
        EMAIL_HOST="",
        EMAIL_HOST_USER="",
        EMAIL_HOST_PASSWORD="",
    )
    def test_incomplete_mail_settings_are_an_error_without_secrets(self):
        data = self.get_metrics()
        email = next(check for check in data["health"] if check["id"] == "email")
        self.assertEqual(email["status"], "error")
        text = payload_text(data)
        self.assertNotIn("App Password", text)

    def test_no_credentials_or_full_paths_are_exposed(self):
        from django.conf import settings

        data = self.get_metrics()
        text = payload_text(data)
        self.assertNotIn("media_root", data["storage"])
        self.assertNotIn(str(settings.MEDIA_ROOT), text)
        self.assertNotIn(str(settings.BASE_DIR), text)
        if settings.EMAIL_HOST_USER:
            self.assertNotIn(settings.EMAIL_HOST_USER, text)
        if settings.EMAIL_HOST_PASSWORD:
            self.assertNotIn(settings.EMAIL_HOST_PASSWORD, text)

    def test_production_with_debug_on_is_reported_as_an_error(self):
        with override_settings(DEPLOYMENT_ENV="production", DEBUG=True):
            data = self.get_metrics()
        self.assertEqual(data["environment"]["name"], "production")
        severities = {item["severity"] for item in data["environment"]["warnings"]}
        self.assertIn("error", severities)

    def test_development_is_named_and_not_treated_as_production(self):
        data = self.get_metrics()
        self.assertEqual(data["environment"]["label"], "Development")
        self.assertFalse(
            any(item["severity"] == "error" for item in data["environment"]["warnings"])
        )

    def test_storage_warning_appears_when_the_disk_is_full(self):
        with override_settings(STORAGE_WARNING_PERCENT=0.0, STORAGE_ERROR_PERCENT=100.0):
            data = self.get_metrics()
        self.assertEqual(data["storage"]["status"], "warning")
        self.assertTrue(data["storage"]["warnings"])

    def test_repeated_failed_sign_ins_are_counted_without_names(self):
        for index in range(5):
            AuditLog.objects.create(
                category=AuditCategory.SECURITY,
                action="auth.login_failed",
                metadata={"username": "staff.metrics"},
                ip_address="10.0.0.9",
            )
        data = self.get_metrics()
        self.assertEqual(data["security"]["failed_logins_24h"], 5)
        self.assertEqual(data["security"]["repeated_addresses"], 1)
        self.assertEqual(data["security"]["repeated_accounts"], 1)
        self.assertNotIn("10.0.0.9", payload_text(data))


class BackupStatusTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = make_user("admin.backup", role=Role.ADMIN, department="DEANS")

    def get_metrics(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(METRICS_URL)
        self.assertEqual(response.status_code, 200)
        return response.data

    def test_no_backup_is_reported_as_missing(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            with override_settings(
                BACKUP_DIR=folder, **CONSOLE_EMAIL, DEPLOYMENT_ENV="development"
            ):
                data = self.get_metrics()
        self.assertEqual(data["backup"]["count"], 0)
        self.assertEqual(data["backup"]["status"], "warning")
        self.assertIsNone(data["backup"]["last_backup_at"])
        self.assertIn("backup_database", data["backup"]["detail"])

    def test_a_fresh_backup_is_reported_as_current(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "icare-backup-20260101-000000.sqlite3").write_bytes(b"x" * 4096)
            with override_settings(
                BACKUP_DIR=folder, **CONSOLE_EMAIL, DEPLOYMENT_ENV="development"
            ):
                data = self.get_metrics()
        self.assertEqual(data["backup"]["count"], 1)
        self.assertEqual(data["backup"]["status"], "operational")
        self.assertEqual(data["backup"]["last_backup_size_bytes"], 4096)
        self.assertIsNotNone(data["backup"]["last_backup_at"])

    def test_a_failed_attempt_is_reported_as_an_error(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "backup-state.json").write_text(
                json.dumps(
                    {
                        "last_attempt_at": timezone.now().isoformat(),
                        "last_attempt_status": "failed",
                        "detail": "The backup could not be written (DiskFull).",
                    }
                ),
                encoding="utf-8",
            )
            with override_settings(
                BACKUP_DIR=folder, **CONSOLE_EMAIL, DEPLOYMENT_ENV="development"
            ):
                data = self.get_metrics()
        self.assertEqual(data["backup"]["status"], "error")
        self.assertIn("DiskFull", data["backup"]["detail"])


class BackupCommandTests(TestCase):
    def test_the_command_writes_a_verified_copy_and_records_it(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            call_command("backup_database", output_dir=folder, stdout=StringIO())
            files = list(Path(folder).glob("icare-backup-*.sqlite3"))
            self.assertEqual(len(files), 1)
            self.assertGreater(files[0].stat().st_size, 0)

            check = sqlite3.connect(files[0])
            try:
                answer = check.execute("PRAGMA quick_check").fetchone()[0]
                tables = check.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type = 'table'"
                ).fetchone()[0]
            finally:
                check.close()
            self.assertEqual(answer, "ok")
            self.assertGreater(tables, 0)

            state = json.loads((Path(folder) / "backup-state.json").read_text())
            self.assertEqual(state["last_attempt_status"], "ok")
            self.assertIn("last_success_at", state)

    def test_a_bad_output_folder_fails_without_deleting_old_backups(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            blocker = Path(folder, "not-a-folder")
            blocker.write_bytes(b"x")
            with self.assertRaises(CommandError):
                call_command(
                    "backup_database", output_dir=str(blocker), stdout=StringIO()
                )
            self.assertTrue(blocker.exists())
