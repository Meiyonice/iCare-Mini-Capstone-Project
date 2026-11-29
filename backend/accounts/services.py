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

from datetime import datetime, time, timedelta

from django.utils import timezone

from accounts.models import Notification, SystemSettings
from sis.models import EnrollmentStatus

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
                    "this is a mistake, contact the Guidance Office."
                ),
            },
        )
        if made:
            created.append(notification)
        return created

    for offset in sorted(set(settings_obj.notify_days_before or []), reverse=True):
        if days_left > offset:
            continue
        notification, made = Notification.objects.get_or_create(
            dedupe_key=f"access-expiring:{user.pk}:{offset}:{expires_on.isoformat()}",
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
