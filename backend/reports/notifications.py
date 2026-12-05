"""Assignment notifications, with exclusions enforced in one place.

Every notification about a report passes through :func:`notify`, which refuses
to deliver to someone excluded from that report. That single guard is what keeps
an excluded administrator from learning that the report exists because a bell
icon told them.
"""

from accounts.models import Notification, Role, User
from accounts.permissions import has_permission
from reports.permissions import is_excluded

# Which notification permission covers each kind. A permission the role lacks
# suppresses the notification, so an administrator can switch a whole class of
# alerts off for a role without touching the workflow.
KIND_PERMISSIONS = {
    Notification.Kind.POOL_REPORT_AVAILABLE: "notifications.assignment",
    Notification.Kind.REPORT_ASSIGNED: "notifications.assignment",
    Notification.Kind.REPORT_CLAIMED: "notifications.assignment",
    Notification.Kind.REPORT_RELEASED: "notifications.assignment",
    Notification.Kind.TRANSFER_REQUESTED: "notifications.transfer",
    Notification.Kind.TRANSFER_ACCEPTED: "notifications.transfer",
    Notification.Kind.TRANSFER_DECLINED: "notifications.transfer",
    Notification.Kind.TRANSFER_CANCELLED: "notifications.transfer",
    # An update request is delivered to the *handler*, so it follows the
    # assignment notification permission rather than the oversight one.
    Notification.Kind.STAFF_UPDATE_REQUESTED: "notifications.assignment",
    Notification.Kind.REPORT_NEEDS_INDEPENDENT: "notifications.oversight",
    Notification.Kind.REASSIGNMENT: "notifications.assignment",
}


def notify(user, kind, title, body="", report=None, dedupe_key=None):
    """Create one notification, or nothing when it must not be delivered."""
    if user is None:
        return None
    if not getattr(user, "is_active", True) or getattr(user, "is_deleted", False):
        return None
    if report is not None and is_excluded(user, report):
        # Hard rule: an excluded person is never told the report exists.
        return None
    permission = KIND_PERMISSIONS.get(kind)
    if permission and not has_permission(user, permission):
        return None
    return Notification.objects.create(
        user=user,
        kind=kind,
        title=title,
        body=body,
        report=report,
        dedupe_key=dedupe_key,
    )


def _audience(roles, report=None, permission=None):
    from accounts.permissions import role_codenames

    queryset = User.objects.filter(
        role__in=roles, is_active=True, deleted_at__isnull=True
    )
    if report is not None:
        queryset = queryset.exclude(reports_involved_in=report)
    if permission:
        allowed = [role for role in roles if permission in role_codenames(role)]
        queryset = queryset.filter(role__in=allowed)
    return queryset


def notify_admins(kind, title, body="", report=None):
    for admin in _audience([Role.ADMIN], report):
        notify(admin, kind, title, body, report)


def notify_coordinators(kind, title, body="", report=None, dedupe_key=None):
    for coordinator in _audience([Role.COORDINATOR], report):
        notify(
            coordinator,
            kind,
            title,
            body,
            report,
            dedupe_key=f"{dedupe_key}:{coordinator.pk}" if dedupe_key else None,
        )


def notify_claimants(kind, title, body="", report=None):
    """Everyone whose role may claim reports, minus anyone excluded from it."""
    from accounts.models import STAFF_ROLES

    for person in _audience(
        list(STAFF_ROLES), report, permission="reports.view_unassigned"
    ):
        notify(person, kind, title, body, report)


def notify_oversight(kind, title, body="", report=None):
    """Coordinators and administrators who may monitor assignments."""
    for person in _audience(
        [Role.COORDINATOR, Role.ADMIN], report, permission="oversight.monitor_assignments"
    ):
        notify(person, kind, title, body, report)
