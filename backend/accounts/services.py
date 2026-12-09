"""
Access rules for students: grace periods, expiry and the notifications that go
with them.

The rules live here (server-side) so that neither frontend can grant access by
hiding or showing a button.

    Active / Currently Enrolled  -> no expiry
    Graduated                    -> grace period, default 30 days
    Dropped                      -> grace period, default 7 days
    Expelled                     -> grace period, default 7 days
    Other Enrollment Termination -> grace period, default 7 days

The grace days are editable by the administrator in SystemSettings.
"""

import hashlib
import hmac
from datetime import datetime, time, timedelta

from django.conf import settings
from django.utils import timezone

from accounts.models import Notification, Role, SystemSettings, User
from sis.models import EnrollmentStatus

# Account IDs follow the school's scheme: ADM-<year>-<3 digits> for
# administrators and STF-<year>-<4 digits> for department personnel.
ACCOUNT_ID_PREFIX = {
    Role.ADMIN: ("ADM", 3),
    Role.PERSONNEL: ("STF", 4),
}


def session_fingerprint(user):
    """
    A non-reversible fingerprint of the account's current password.

    It is embedded in issued JWTs so a password change invalidates access
    tokens immediately, not only the refresh tokens that ``revoke_sessions``
    blacklists. Changing ``SECRET_KEY`` also invalidates every session, which
    is the desired effect of rotating it.
    """
    secret = settings.SECRET_KEY.encode("utf-8")
    password = (user.password or "").encode("utf-8")
    return hmac.new(secret, password, hashlib.sha256).hexdigest()[:32]


def revoke_sessions(user):
    """Blacklist every refresh token the account still holds.

    A password change must end existing sessions, not only gate new API calls:
    otherwise a refresh token stolen before the change keeps working. Called by
    the administrator reset and by the student's own SIS-verified reset so both
    paths behave identically.
    """
    # Imported here: the token_blacklist app is not ready at module import.
    from rest_framework_simplejwt.token_blacklist.models import (
        BlacklistedToken,
        OutstandingToken,
    )

    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def next_account_id(role, year=None):
    """Return the next free Account ID for a staff role, e.g. STF-2026-0002."""
    prefix, width = ACCOUNT_ID_PREFIX.get(role, ("STF", 4))
    year = year or timezone.localdate().year
    stem = f"{prefix}-{year}-"
    used = User.objects.filter(username__startswith=stem).values_list("username", flat=True)
    highest = 0
    for value in used:
        tail = value[len(stem):]
        if tail.isdigit():
            highest = max(highest, int(tail))
    return f"{stem}{highest + 1:0{width}d}"

GRACE_FIELD_BY_STATUS = {
    EnrollmentStatus.GRADUATED: "grace_days_graduated",
    EnrollmentStatus.DROPPED: "grace_days_dropped",
    EnrollmentStatus.EXPELLED: "grace_days_expelled",
    EnrollmentStatus.OTHER_TERMINATION: "grace_days_other_termination",
}


def grace_days_for(status, settings_obj=None):
    """How many days of access this status grants after its effective date."""
    settings_obj = settings_obj or SystemSettings.load()
    field = GRACE_FIELD_BY_STATUS.get(status)
    if field is None:
        return 0
    return getattr(settings_obj, field)


def compute_access_expires_at(record, settings_obj=None):
    """
    When does this student's iCare access end?

    None means "no expiry" (currently enrolled). The grace period starts on the
    status effective date and runs to the end of the last grace day, in the
    server's local time zone.
    """
    settings_obj = settings_obj or SystemSettings.load()

    if record.enrollment_status == EnrollmentStatus.ACTIVE:
        return None

    # A status was set without a date: fall back to the day the record was last
    # updated so access does not silently last forever. Admin validation
    # normally prevents this by requiring status_effective_date.
    start = record.status_effective_date or timezone.localdate(record.updated_at)
    last_day = start + timedelta(days=grace_days_for(record.enrollment_status, settings_obj))
    naive_end = datetime.combine(last_day, time(23, 59, 59))
    return timezone.make_aware(naive_end, timezone.get_current_timezone())


def sync_student_access(user, save=True, settings_obj=None):
    """
    Recompute one student's access from their SIS record.

    Safe to call repeatedly: it only writes when something actually changed, and
    notification dedupe keys stop the same reminder being created twice.
    """
    record = getattr(user, "student_record", None)
    if record is None or not user.is_student:
        return user

    expiry = compute_access_expires_at(record, settings_obj)
    user.access_expires_at = expiry

    if expiry is not None and expiry <= timezone.now():
        if user.access_disabled_at is None:
            user.access_disabled_at = timezone.now()
    elif user.access_disabled_at is not None:
        # Enrolment was restored; clear the system lock (is_active, the manual
        # admin switch, is deliberately left alone).
        user.access_disabled_at = None

    if save:
        user.save(
            update_fields=["access_expires_at", "access_disabled_at", "updated_at"]
        )
    return user


def create_access_notifications(user, today=None, settings_obj=None):
    """
    Create the reminders due for this student.

    30 days before   -> "expires soon"
     7 days before   -> reminder
     expiry day      -> "grace period ended, sign-in disabled"

    Students on a 7-day grace period simply never reach the 30-day threshold.
    """
    if user.access_expires_at is None:
        return []

    settings_obj = settings_obj or SystemSettings.load()
    today = today or timezone.localdate()
    expires_on = timezone.localtime(user.access_expires_at).date()
    days_left = (expires_on - today).days

    created = []

    if days_left < 0:
        notification, made = Notification.objects.get_or_create(
            dedupe_key=f"access-expired:{user.pk}:{expires_on.isoformat()}",
            defaults={
                "user": user,
                "kind": Notification.Kind.ACCESS_EXPIRED,
                "title": "Your iCare access has ended",
                "body": (
                    "Your grace period ended on "
                    f"{expires_on:%B %d, %Y} and sign-in is now disabled. "
                    "Your account and report history are kept. If you believe "
                    "this is a mistake, contact an iCare administrator."
                ),
            },
        )
        if made:
            created.append(notification)
        return created

    # Only the nearest threshold that has been reached fires. Iterating every
    # threshold >= days_left would create the 30-day and the 7-day reminder at
    # once for a student in a 7-day grace period, or for any student whose
    # expiry was backdated — two identical notifications for one event.
    offsets = sorted(set(settings_obj.notify_days_before or []))
    due_offset = next((offset for offset in offsets if days_left <= offset), None)
    if due_offset is None:
        return []

    notification, made = Notification.objects.get_or_create(
        dedupe_key=f"access-expiring:{user.pk}:{due_offset}:{expires_on.isoformat()}",
        defaults={
            "user": user,
            "kind": Notification.Kind.ACCESS_EXPIRING,
            "title": f"Your iCare access expires in {days_left} day"
            + ("" if days_left == 1 else "s"),
            "body": (
                f"Access ends on {expires_on:%B %d, %Y}. You can still send "
                "reports and read replies until then. After that your account "
                "and report history are kept, but sign-in is disabled."
            ),
        },
    )
    if made:
        created.append(notification)

    return created
