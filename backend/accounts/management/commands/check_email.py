"""
Operator check for real email delivery.

It reports the settings Django will actually use, never prints the SMTP
password, and refuses to claim delivery when the console backend is active.
Run it after editing backend/.env:

    python manage.py check_email
    python manage.py check_email --to you@example.com
"""

import json
from datetime import datetime
from email.utils import parseaddr

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts.recovery import _send

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
CONSOLE_BACKEND = "django.core.mail.backends.console.EmailBackend"


def _mask(value):
    """Show enough of a username to identify it, never enough to reuse it."""
    if not value:
        return "(not set)"
    local, _, domain = value.partition("@")
    if domain:
        return f"{local[:2]}***@{domain}"
    return f"{value[:2]}***"


class Command(BaseCommand):
    help = (
        "Show the effective email configuration and optionally send a test "
        "message. The SMTP password is never printed."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--to",
            dest="recipient",
            metavar="ADDRESS",
            help="Send a test message to this address.",
        )
        parser.add_argument(
            "--json",
            action="store_true",
            dest="as_json",
            help="Print the redacted configuration as JSON.",
        )

    def handle(self, *args, **options):
        config = self._config()
        errors, warnings = self._issues(config)

        if options["as_json"]:
            payload = dict(config, errors=errors, warnings=warnings)
            self.stdout.write(json.dumps(payload, indent=2))
        else:
            self._print_config(config)

        for warning in warnings:
            self.stderr.write(self.style.WARNING(warning))
        for error in errors:
            self.stderr.write(self.style.ERROR(error))

        recipient = (options.get("recipient") or "").strip()
        if not recipient:
            if errors:
                raise CommandError("Email delivery is not ready; see the errors above.")
            if not config["real_delivery"]:
                self.stdout.write(
                    self.style.WARNING(
                        "Development mode: messages print in the runserver terminal "
                        "and are NOT delivered to a real inbox."
                    )
                )
            return

        if not config["real_delivery"]:
            raise CommandError(
                "The active backend is the development console, so the test "
                "message was NOT delivered. Configure an SMTP sender in "
                "backend/.env, then run this again."
            )
        if errors:
            raise CommandError("Email delivery is not ready; fix the errors above first.")

        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sent = _send(
            "iCare email delivery test",
            (
                "This is a test message from iCare.\n\n"
                f"Generated at {stamp}.\n\n"
                "If you received this, the configured sender can deliver recovery "
                "and verification mail."
            ),
            recipient,
        )
        if not sent:
            raise CommandError(
                "The SMTP server did not accept the test message. Read the "
                "delivery error in the backend log; passwords, message bodies and "
                "tokens are never logged."
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"The SMTP server accepted the test message for {recipient}. "
                "Check that inbox and its spam folder."
            )
        )

    def _config(self):
        backend = settings.EMAIL_BACKEND
        provider = getattr(
            settings,
            "EMAIL_PROVIDER",
            "smtp" if backend.endswith("smtp.EmailBackend") else "console",
        )
        return {
            "backend": backend,
            "provider": provider,
            "provider_explicit": bool(
                getattr(settings, "EMAIL_PROVIDER_EXPLICIT", "")
            ),
            "real_delivery": backend.endswith("smtp.EmailBackend"),
            "host": settings.EMAIL_HOST or "(not set)",
            "port": settings.EMAIL_PORT,
            "encryption": (
                "SSL"
                if settings.EMAIL_USE_SSL
                else ("TLS" if settings.EMAIL_USE_TLS else "none")
            ),
            "username": _mask(settings.EMAIL_HOST_USER),
            "username_address": settings.EMAIL_HOST_USER or "",
            "password_set": bool(settings.EMAIL_HOST_PASSWORD),
            "sender": settings.DEFAULT_FROM_EMAIL,
            "sender_address": parseaddr(settings.DEFAULT_FROM_EMAIL)[1],
            "frontend_base_url": settings.FRONTEND_BASE_URL,
            "timeout_seconds": settings.EMAIL_TIMEOUT,
            "debug": settings.DEBUG,
            "smtp_values_present": bool(
                getattr(settings, "EMAIL_SMTP_CONFIGURED", False)
            ),
        }

    def _print_config(self, config):
        self.stdout.write("Effective email configuration")
        self.stdout.write(f"  Provider         : {config['provider']}")
        self.stdout.write(
            "  Selected by      : "
            + ("EMAIL_PROVIDER" if config["provider_explicit"] else "automatic")
        )
        self.stdout.write(f"  Backend          : {config['backend']}")
        self.stdout.write(
            "  Mode             : "
            + ("real SMTP delivery" if config["real_delivery"] else "development console")
        )
        self.stdout.write(f"  Host / port      : {config['host']}:{config['port']}")
        self.stdout.write(f"  Encryption       : {config['encryption']}")
        self.stdout.write(f"  Sender username  : {config['username']}")
        self.stdout.write(
            "  Password         : "
            + ("set (never printed)" if config["password_set"] else "NOT SET")
        )
        self.stdout.write(f"  From address     : {config['sender']}")
        self.stdout.write(f"  Reset page base  : {config['frontend_base_url']}")
        self.stdout.write(f"  Timeout          : {config['timeout_seconds']}s")
        self.stdout.write(f"  DEBUG            : {config['debug']}")
        self.stdout.write("")

    def _issues(self, config):
        """(blocking errors, non-blocking warnings) for the current settings."""
        errors = []
        warnings = []
        backend = config["backend"]

        if config["real_delivery"]:
            if config["host"] == "(not set)":
                errors.append(
                    "EMAIL_HOST is empty but the SMTP backend is active. Set it in backend/.env."
                )
            host = config["host"].lower()
            if host.endswith("gmail.com"):
                if config["username"] == "(not set)":
                    errors.append(
                        "Gmail requires EMAIL_HOST_USER, the full sender Gmail address."
                    )
                if not config["password_set"]:
                    errors.append(
                        "Gmail requires EMAIL_HOST_PASSWORD to hold a 16-character "
                        "App Password, not the normal account password (remove the "
                        "spaces Google shows)."
                    )
                sender = (config["sender_address"] or "").lower()
                account = (config["username_address"] or "").lower()
                if sender and account and sender != account:
                    errors.append(
                        "Gmail sends as the signed-in account. Set DEFAULT_FROM_EMAIL "
                        f"to {account} (or a verified 'Send mail as' alias); the "
                        f"current From address is {sender}."
                    )
                if config["port"] == 465 and config["encryption"] != "SSL":
                    warnings.append(
                        "Gmail on port 465 expects EMAIL_USE_SSL=True and "
                        "EMAIL_USE_TLS=False. Port 587 with TLS is the other valid pair."
                    )
                if config["port"] == 587 and config["encryption"] == "SSL":
                    warnings.append(
                        "Gmail on port 587 expects TLS (EMAIL_USE_TLS=True, "
                        "EMAIL_USE_SSL=False), not SSL."
                    )
            if "no-reply@icare.local" in config["sender"].lower():
                warnings.append(
                    "DEFAULT_FROM_EMAIL is still the local placeholder. Set it to the "
                    "sender address; the provider may reject or rewrite it."
                )
            if "127.0.0.1" in config["frontend_base_url"] or "localhost" in config["frontend_base_url"]:
                warnings.append(
                    "FRONTEND_BASE_URL points at this computer. A recipient opening the "
                    "link on a phone or another PC cannot reach it; use a LAN or public "
                    "address."
                )
        elif backend.endswith("console.EmailBackend"):
            if not config["debug"]:
                errors.append(
                    "The console backend is active while DEBUG is off. Real delivery "
                    "is disabled; configure SMTP in backend/.env."
                )
        else:
            errors.append(
                f"The active backend is not SMTP ({backend}), so real delivery is disabled."
            )

        return errors, warnings
