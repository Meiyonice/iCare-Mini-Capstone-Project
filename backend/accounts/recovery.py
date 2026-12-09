"""
Self-service password recovery and verified email addresses for staff.

Students already recover through the SIS: they prove their identity with the
Student ID and school password and receive a signed ticket (see accounts.tickets).
Personnel and administrators have no SIS record, so their recovery proves
ownership of an email address instead.

Two rules drive everything here:

* a recovery email only goes to an address the account holder has verified,
  never to an address an administrator typed;
* a reset token is random, stored only as a hash, expires in 15 minutes, is
  single-use, and is invalidated when the password changes.
"""

import hashlib
import logging
import secrets
import smtplib
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from accounts.models import PasswordRecoveryToken, Role, User
from accounts.password_policy import stamp

logger = logging.getLogger(__name__)

# The same answer is returned for every request: known account, unknown account,
# student account, missing email, unverified email. It deliberately says "will
# be sent" rather than "has been sent" so a failed delivery is not a false
# claim either.
RECOVERY_RESPONSE = (
    "If an account matches the information provided, password recovery "
    "instructions will be sent to its registered email address."
)

STAFF_ROLES = (Role.PERSONNEL, Role.ADMIN)

RECOVERY_TIMEOUT_SECONDS = 15 * 60
EMAIL_VERIFICATION_TIMEOUT_SECONDS = 24 * 60 * 60


class RecoveryError(Exception):
    """A recovery token is invalid, expired, already used or no longer allowed."""


class EmailVerificationError(Exception):
    """A pending-email verification link is invalid or has expired."""


def hash_token(raw_token):
    """The only form of a token that is ever stored."""
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def _new_token():
    return secrets.token_urlsafe(32)


def _frontend_base():
    return (getattr(settings, "FRONTEND_BASE_URL", "") or "").rstrip("/")


def recovery_url(raw_token):
    return f"{_frontend_base()}/reset-password?token={raw_token}"


def verification_url(raw_token):
    return f"{_frontend_base()}/verify-email?token={raw_token}"


def _client_ip(request):
    if request is None:
        return None
    from audit.services import client_ip

    return client_ip(request)


def _send(subject, body, recipient):
    """
    Deliver one message.

    A delivery problem must never be reported as success, so failures are logged
    without the body, the token, the recipient address or the SMTP password, and
    the caller decides what to tell the user. The return value is True only when
    the backend reported that at least one message was accepted.
    """
    if not recipient:
        logger.warning("Email was not sent because no recipient address is available.")
        return False
    try:
        sent = send_mail(
            subject,
            body,
            getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@icare.local"),
            [recipient],
            fail_silently=False,
        )
    except smtplib.SMTPAuthenticationError:
        logger.error(
            "Email delivery failed: the SMTP server rejected the sender credentials. "
            "Check the provider username and password/App Password."
        )
        return False
    except (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected, TimeoutError, OSError) as exc:
        logger.error(
            "Email delivery failed: the SMTP server could not be reached (%s).",
            type(exc).__name__,
        )
        return False
    except smtplib.SMTPResponseException as exc:
        logger.error(
            "Email delivery failed: the SMTP server returned code %s (%s).",
            getattr(exc, "smtp_code", "unknown"),
            type(exc).__name__,
        )
        return False
    except smtplib.SMTPException as exc:
        logger.error(
            "Email delivery failed: the SMTP server reported an error (%s).",
            type(exc).__name__,
        )
        return False
    except Exception:  # noqa: BLE001 - any other backend failure is handled the same way
        logger.exception("Email delivery failed unexpectedly.")
        return False

    if not sent:
        logger.error("Email delivery failed: the mail backend accepted no message.")
        return False
    return True


def recovery_token_state(raw_token):
    """The token row if the link is still usable, else None.

    Reading never consumes the token: the reset page can tell the reader that a
    link has expired before they type a password, and the confirm step still
    claims the token atomically.
    """
    digest = hash_token(raw_token)
    token = (
        PasswordRecoveryToken.objects.select_related("user")
        .filter(token_hash=digest)
        .first()
    )
    if token is None or token.used_at is not None or token.expires_at <= timezone.now():
        return None
    if not recovery_eligible(token.user):
        return None
    return token


def recovery_eligible(user):
    """May this account use the email recovery flow at all?"""
    if user is None:
        return False
    if user.role not in STAFF_ROLES:
        return False
    if user.deleted_at is not None or not user.is_active:
        return False
    if not user.has_active_access():
        return False
    return user.has_verified_email


def invalidate_recovery_tokens(user):
    """Burn every unused token. Called on every password change."""
    PasswordRecoveryToken.objects.filter(user=user, used_at__isnull=True).update(
        used_at=timezone.now()
    )


@transaction.atomic
def issue_recovery_token(user, request=None):
    """Return a new raw token, invalidating any earlier outstanding one."""
    invalidate_recovery_tokens(user)
    raw = _new_token()
    PasswordRecoveryToken.objects.create(
        user=user,
        token_hash=hash_token(raw),
        expires_at=timezone.now() + timedelta(seconds=RECOVERY_TIMEOUT_SECONDS),
        requested_ip=_client_ip(request),
    )
    return raw


def send_recovery_email(user, raw_token):
    # Defensive: never mail an address the account holder has not verified.
    if not user.has_verified_email:
        return False
    body = (
        "We received a request to reset the password for your iCare account.\n\n"
        f"Open this link to choose a new password:\n{recovery_url(raw_token)}\n\n"
        "The link expires in 15 minutes and can be used once. If you did not ask "
        "for this, you can ignore this message; your password has not changed."
    )
    return _send("Reset your iCare password", body, user.contact_email)


def send_password_changed_notice(user, *, sessions_revoked=False, source="settings"):
    if not user.has_verified_email:
        return False
    if source == "recovery":
        intro = "Your iCare password was just changed from the password recovery page."
    else:
        intro = "Your iCare password was just changed from Account Settings."
    parts = [intro]
    if sessions_revoked:
        parts.append("All existing sessions were signed out.")
    parts.append(
        "If this was not you, change it again immediately and contact the "
        "school administrator."
    )
    return _send("Your iCare password was changed", "\n\n".join(parts), user.contact_email)


def normalise_email(value):
    return (value or "").strip().lower()


@transaction.atomic
def start_email_change(user, email, request=None):
    """
    Remember a new address and return the raw verification token.

    ``contact_email`` is not touched yet. If verification never happens, the
    previous verified address stays the recovery destination.
    """
    email = normalise_email(email)
    if not email:
        raise EmailVerificationError("Enter the email address you want to use.")
    if user.is_deleted or not user.is_active:
        raise EmailVerificationError(
            "This account is not active. Contact the school administrator."
        )
    if email == normalise_email(user.contact_email) and user.has_verified_email:
        raise EmailVerificationError("That email address is already verified.")

    raw = _new_token()
    user.pending_email = email
    user.pending_email_token_hash = hash_token(raw)
    user.pending_email_expires_at = timezone.now() + timedelta(
        seconds=EMAIL_VERIFICATION_TIMEOUT_SECONDS
    )
    user.save(
        update_fields=[
            "pending_email",
            "pending_email_token_hash",
            "pending_email_expires_at",
            "updated_at",
        ]
    )
    return raw


@transaction.atomic
def clear_pending_email(user):
    """Forget a pending address when its verification mail could not be sent.

    ``start_email_change`` stores the address before delivery is attempted, so
    a failed send has to undo that state. Otherwise the next page load reports
    a verification message that the provider never accepted.
    """
    if not (
        user.pending_email
        or user.pending_email_token_hash
        or user.pending_email_expires_at
    ):
        return
    user.pending_email = ""
    user.pending_email_token_hash = ""
    user.pending_email_expires_at = None
    user.save(
        update_fields=[
            "pending_email",
            "pending_email_token_hash",
            "pending_email_expires_at",
            "updated_at",
        ]
    )


def send_verification_email(user, raw_token):
    if not user.pending_email:
        return False
    body = (
        "Confirm this address so iCare can send you password recovery "
        "instructions.\n\n"
        f"Open this link to verify it:\n{verification_url(raw_token)}\n\n"
        "The link expires in 24 hours. Until you confirm it, your current "
        "verified email remains the recovery destination. If you did not ask "
        "for this, you can ignore this message."
    )
    return _send("Verify your iCare email address", body, user.pending_email)


def send_email_change_notice(previous_email):
    """Warn the old, still-verified address that a change was requested."""
    if not previous_email:
        return False
    body = (
        "A request was made to use a different email address for iCare password "
        "recovery on your account.\n\n"
        "Nothing has changed yet. This address stays the recovery destination "
        "until the new one is verified. If you did not request this, sign in and "
        "review your Account Settings, then contact the school administrator."
    )
    return _send("An iCare email change was requested", body, previous_email)


def send_email_changed_notice(previous_email, new_email):
    """Tell the old address that the recovery address has actually changed."""
    if not previous_email:
        return False
    body = (
        "The email address iCare uses for your password recovery was just "
        f"changed to {new_email}, after that inbox confirmed the request.\n\n"
        "If you did not make this change, contact the school administrator "
        "immediately and change your iCare password."
    )
    return _send("Your iCare recovery email was changed", body, previous_email)


@transaction.atomic
def confirm_email(raw_token):
    """Consume a verification token and make the pending address the verified one.

    Returns ``(user, previous_email)`` so the caller can warn the old address
    after the transaction commits, without holding a row lock during delivery.
    """
    digest = hash_token(raw_token)
    now = timezone.now()
    user = (
        User.objects.select_for_update()
        .filter(
            pending_email_token_hash=digest,
            pending_email_expires_at__gt=now,
        )
        .exclude(pending_email="")
        .first()
    )
    if user is None:
        raise EmailVerificationError(
            "This verification link is invalid or has expired. Request a new one "
            "from Account Settings."
        )
    if user.is_deleted or not user.is_active:
        raise EmailVerificationError(
            "This account is not active. Contact the school administrator."
        )

    previous_email = user.contact_email if user.has_verified_email else ""
    user.contact_email = normalise_email(user.pending_email)
    user.contact_email_verified_at = now
    user.pending_email = ""
    user.pending_email_token_hash = ""
    user.pending_email_expires_at = None
    user.save(
        update_fields=[
            "contact_email",
            "contact_email_verified_at",
            "pending_email",
            "pending_email_token_hash",
            "pending_email_expires_at",
            "updated_at",
        ]
    )
    return user, previous_email


@transaction.atomic
def confirm_recovery(raw_token, new_password):
    """
    Atomically consume a token and set the new password.

    The token is claimed with a conditional UPDATE. Only the transaction that
    changes ``used_at`` from NULL can continue, so two concurrent submissions
    cannot both succeed, even on a database where ``SELECT ... FOR UPDATE`` is
    a no-op (SQLite).
    """
    digest = hash_token(raw_token)
    now = timezone.now()
    token = (
        PasswordRecoveryToken.objects.select_related("user")
        .filter(token_hash=digest)
        .first()
    )
    if token is None or token.used_at is not None or token.expires_at <= now:
        raise RecoveryError(
            "This reset link is invalid or has expired. Request a new one."
        )

    user = token.user
    if not recovery_eligible(user):
        raise RecoveryError(
            "This account cannot reset its password by email right now. Contact "
            "the school administrator."
        )

    claimed = PasswordRecoveryToken.objects.filter(
        pk=token.pk, used_at__isnull=True, expires_at__gt=now
    ).update(used_at=now)
    if not claimed:
        raise RecoveryError(
            "This reset link is invalid or has expired. Request a new one."
        )

    # A reset ends every other outstanding reset link too.
    PasswordRecoveryToken.objects.filter(user=user, used_at__isnull=True).update(
        used_at=now
    )

    user.set_password(new_password)
    user.must_change_password = False
    stamp(user)
    user.save(
        update_fields=[
            "password",
            "must_change_password",
            "password_policy_version",
            "updated_at",
        ]
    )
    return user
