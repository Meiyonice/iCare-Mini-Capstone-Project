"""Report notifications.

Every notification about a report passes through :func:`notify`, which refuses to
deliver to an office that is not involved and to a disabled account. That single
guard is what keeps the bell honest: it can only ever announce work the reader
may actually open.
"""

from accounts.models import Notification, Role, User
from accounts.permissions import has_permission

# Which capability covers each kind. A role without it is not notified, so a
# class of alerts can never reach somebody who cannot follow it up.
KIND_PERMISSIONS = {
    Notification.Kind.NEW_REPORT: "reports.view",
    Notification.Kind.REPORT_UPDATE: "reports.view",
    Notification.Kind.NEW_MESSAGE: "reports.view",
    Notification.Kind.COORDINATION_REQUESTED: "reports.decide_coordination",
    Notification.Kind.COORDINATION_ACCEPTED: "reports.view",
    Notification.Kind.COORDINATION_DECLINED: "reports.view",
    Notification.Kind.REPORT_OVERDUE: "oversight.monitor",
    Notification.Kind.CRITICAL_ESCALATION: "oversight.monitor",
}


def _may_see(report, user):
    """Department scope, with one deliberate exception.

    An office that has been *invited* to coordinate is told about it (that is
    how the invitation reaches them) even though reading the report still waits
    for their acceptance.
    """
    if report is None:
        return True
    from reports.models import InvolvementStatus
    from reports.permissions import can_view_report, department_of

    if can_view_report(user, report):
        return True
    code = department_of(user)
    if not code:
        return False
    return report.involvements.filter(
        department=code, status=InvolvementStatus.PENDING
    ).exists()


def notify(user, kind, title, body="", report=None, dedupe_key=None):
    """Create one notification, or nothing when it must not be delivered."""
    if user is None:
        return None
    if not getattr(user, "is_active", True) or getattr(user, "is_deleted", False):
        return None
    if report is not None and not _may_see(report, user):
        return None
    # Capability gating is a staff concern: a student's own report updates are
    # never filtered by a staff capability they do not have.
    permission = KIND_PERMISSIONS.get(kind)
    if (
        permission
        and getattr(user, "role", None) != Role.STUDENT
        and not has_permission(user, permission)
    ):
        return None
    return Notification.objects.create(
        user=user,
        kind=kind,
        title=title,
        body=body,
        report=report,
        dedupe_key=dedupe_key,
    )


def notify_department(department_code, kind, title, body="", report=None):
    """Tell the active personnel of one office, and nobody else."""
    if not department_code:
        return []
    people = User.objects.filter(
        role__in=[Role.PERSONNEL, Role.ADMIN],
        department=department_code,
        is_active=True,
        deleted_at__isnull=True,
    )
    return [notify(person, kind, title, body, report) for person in people]


def notify_admins(kind, title, body="", report=None):
    for admin in User.objects.filter(
        role=Role.ADMIN, is_active=True, deleted_at__isnull=True
    ):
        notify(admin, kind, title, body, report)
