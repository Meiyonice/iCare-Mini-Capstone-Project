"""
Staff invitations.

An administrator creates a staff account without a password. The account is
stored inactive and a single-use invitation link is emailed to the address the
administrator entered. The staff member opens the link, chooses a password that
meets the existing policy, and only then does the account become usable.

Rules, in one place so neither frontend can change them:

* the raw token is never stored — only its SHA-256;
* a token is single-use and expires after ``STAFF_INVITATION_TTL_DAYS`` (7 days
  by default, configurable in settings);
* re-sending revokes the earlier invitation, so a pending account never has two
  usable links;
* opening the link activates nothing; activation happens only when a valid
  password is submitted;
* an activation notifies every administrator through the normal in-app
  notification system, once per administrator and account.
"""

import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from accounts.models import Notification, Role, StaffInvitation, User
from accounts.password_policy import stamp
from accounts.recovery import _send
from audit.services import record

logger = logging.getLogger(__name__)

DEFAULT_TTL_DAYS = 7

MESSAGE_MISSING = "This page needs the invitation link from your email."
MESSAGE_INVALID = (
    "This invitation link is not valid. Ask an iCare administrator to send a new one."
)
MESSAGE_USED = (
    "This invitation has already been used. Sign in with your account, or ask an "
    "administrator to resend the invitation."
)
MESSAGE_REVOKED = (
    "This invitation was cancelled by an administrator. Ask for a new invitation."
)


class InvitationError(Exception):
    """An invitation link cannot be used to activate the account."""


def ttl_days():
    """The configured lifetime, in whole days."""
    value = getattr(settings, "STAFF_INVITATION_TTL_DAYS", DEFAULT_TTL_DAYS)
    try:
        return max(int(value), 1)
    except (TypeError, ValueError):
        return DEFAULT_TTL_DAYS


def hash_token(raw_token):
    """The only form of a token that is ever stored."""
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def _new_token():
    return secrets.token_urlsafe(32)


def _frontend_base():
    return (getattr(settings, "FRONTEND_BASE_URL", "") or "").rstrip("/")


def invitation_url(raw_token):
    return f"{_frontend_base()}/staff-invitation?token={raw_token}"


def latest_invitation(user):
    return user.staff_invitations.order_by("-created_at").first()


def revoke_open_invitations(user, when=None):
    """Cancel every invitation the account can still use. Returns the count."""
    return StaffInvitation.objects.filter(
        user=user, used_at__isnull=True, revoked_at__isnull=True
    ).update(revoked_at=when or timezone.now())


def is_pending_account(user):
    """A created-but-never-activated staff account.

    Inactive with an unfinished invitation. A disabled account that has signed
    in before (or has no invitation) is a disabled account, not a pending one.
    """
    if user.role == Role.STUDENT or user.deleted_at is not None or user.is_active:
        return False
    invitation = latest_invitation(user)
    return invitation is not None and invitation.used_at is None


@transaction.atomic
def issue_invitation(user, actor=None):
    """Create a fresh invitation, cancelling any earlier one. Returns the raw token."""
    revoke_open_invitations(user)
    raw = _new_token()
    StaffInvitation.objects.create(
        user=user,
        token_hash=hash_token(raw),
        invited_by=actor,
        expires_at=timezone.now() + timedelta(days=ttl_days()),
    )
    return raw


def send_invitation_email(user, raw_token):
    days = ttl_days()
    role_label = user.get_role_display()
    office = f"\nOffice: {user.department_label}" if user.department_label else ""
    body = (
        f"Hello {user.full_name or user.username},\n\n"
        "An iCare administrator has invited you to join iCare, the school's "
        "concern-reporting system for students and staff.\n\n"
        f"Account ID: {user.username}\n"
        f"Role: {role_label}{office}\n\n"
        "Open this link to set your password and finish creating your account:\n"
        f"{invitation_url(raw_token)}\n\n"
        f"The link expires in {days} day{'s' if days != 1 else ''} and can be used "
        "once. Opening it does nothing on its own; your account becomes active only "
        "after you set a password. Until then you cannot sign in.\n\n"
        "If you were not expecting this invitation, you can ignore this message."
    )
    return _send("You are invited to join iCare", body, user.contact_email)


def invite(user, actor=None, request=None, action="user.invited"):
    """Issue and send an invitation. Returns ``(sent, error_message)``.

    The invitation row is kept even when delivery fails, so the administrator
    can resend it instead of creating a second account.
    """
    raw = issue_invitation(user, actor)
    sent = send_invitation_email(user, raw)
    if sent:
        StaffInvitation.objects.filter(user=user, token_hash=hash_token(raw)).update(
            sent_at=timezone.now()
        )
    else:
        logger.warning("Staff invitation for account %s could not be delivered.", user.pk)
    record(action, actor=actor, target=user, request=request, delivered=sent)
    return sent


def invitation_state(raw_token):
    """The invitation row, or ``None`` when the link cannot activate an account."""
    if not raw_token:
        return None
    invitation = (
        StaffInvitation.objects.select_related("user")
        .filter(token_hash=hash_token(raw_token))
        .first()
    )
    if invitation is None or not invitation.is_usable:
        return None
    return invitation


def invitation_message(invitation):
    """A sentence that explains why a link cannot be used."""
    if invitation is None:
        return MESSAGE_INVALID
    status = invitation.status
    if status == StaffInvitation.Status.USED:
        return MESSAGE_USED
    if status == StaffInvitation.Status.REVOKED:
        return MESSAGE_REVOKED
    if status == StaffInvitation.Status.EXPIRED:
        ended = timezone.localtime(invitation.expires_at)
        return (
            f"This invitation expired on {ended:%B %d, %Y at %I:%M %p}. "
            "Ask an iCare administrator to send a new one."
        )
    return MESSAGE_INVALID


def describe(invitation):
    """The account details the activation page may show. Nothing sensitive."""
    user = invitation.user
    return {
        "full_name": user.display_name,
        "account_id": user.username,
        "role_label": user.get_role_display(),
        "department": user.department_label,
        "expires_at": invitation.expires_at,
        "expires_in_days": max(
            (timezone.localdate(invitation.expires_at) - timezone.localdate()).days, 0
        ),
    }


def _notify_admins(user, when):
    """Tell every active administrator that an invited account is now in use."""
    admins = (
        User.objects.filter(role=Role.ADMIN, is_active=True, deleted_at__isnull=True)
        .exclude(pk=user.pk)
    )
    created = 0
    for admin in admins:
        notification, made = Notification.objects.get_or_create(
            dedupe_key=f"staff-activated:{user.pk}:{admin.pk}",
            defaults={
                "user": admin,
                "kind": Notification.Kind.STAFF_ACTIVATED,
                "title": f"{user.display_name} activated their staff account",
                "body": (
                    f"{user.display_name} ({user.username}, {user.get_role_display()}) "
                    f"finished setting up their iCare account on "
                    f"{timezone.localtime(when):%B %d, %Y at %I:%M %p}. "
                    "They can now sign in."
                ),
            },
        )
        if made:
            created += 1
    return created


@transaction.atomic
def accept_invitation(raw_token, password):
    """Activate the account behind a valid invitation. Returns the user.

    The token is claimed with a conditional UPDATE, so two submissions of the
    same link cannot both succeed, even where row locking is a no-op (SQLite).
    """
    now = timezone.now()
    digest = hash_token(raw_token or "")
    invitation = (
        StaffInvitation.objects.select_related("user")
        .filter(token_hash=digest)
        .first()
    )
    if invitation is None:
        raise InvitationError(MESSAGE_INVALID)
    if invitation.used_at is not None:
        raise InvitationError(MESSAGE_USED)
    if invitation.revoked_at is not None:
        raise InvitationError(MESSAGE_REVOKED)
    if invitation.expires_at <= now:
        raise InvitationError(invitation_message(invitation))

    user = invitation.user
    if user.deleted_at is not None:
        raise InvitationError(
            "This account is no longer available. Contact an iCare administrator."
        )
    if user.is_active:
        # The account was already activated (or enabled by an administrator);
        # the link must not set a new password on a live account.
        raise InvitationError(
            "This account is already active. Sign in with your Account ID instead."
        )

    claimed = StaffInvitation.objects.filter(
        pk=invitation.pk, used_at__isnull=True, revoked_at__isnull=True
    ).update(used_at=now)
    if not claimed:
        raise InvitationError(MESSAGE_USED)

    # Any other outstanding invitation for this account is now pointless.
    StaffInvitation.objects.filter(
        user=user, used_at__isnull=True, revoked_at__isnull=True
    ).exclude(pk=invitation.pk).update(revoked_at=now)

    user.set_password(password)
    user.must_change_password = False
    user.is_active = True
    if not user.contact_email_verified_at:
        # Opening the link proves the address reaches its owner, so recovery may
        # use it from now on.
        user.contact_email_verified_at = now
    stamp(user)
    user.save(
        update_fields=[
            "password",
            "must_change_password",
            "is_active",
            "contact_email_verified_at",
            "password_policy_version",
            "updated_at",
        ]
    )
    _notify_admins(user, now)
    return user


def find_invitation(raw_token):
    """The token row whatever its state, so an error can say why it failed."""
    if not raw_token:
        return None
    return (
        StaffInvitation.objects.select_related("user")
        .filter(token_hash=hash_token(raw_token.strip()))
        .first()
    )


class InvitationActivateSerializer(serializers.Serializer):
    """Token plus the password the invitee chooses."""

    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        raw_token = attrs["token"].strip()
        invitation = invitation_state(raw_token)
        if invitation is None:
            reason = invitation_message(find_invitation(raw_token))
            raise serializers.ValidationError({"token": reason})
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": "The two passwords do not match."}
            )
        try:
            validate_password(attrs["new_password"], user=invitation.user)
        except Exception as exc:  # Django's ValidationError carries the messages
            messages = getattr(exc, "messages", None) or [str(exc)]
            raise serializers.ValidationError({"new_password": list(messages)}) from exc
        attrs["invitation"] = invitation
        return attrs
