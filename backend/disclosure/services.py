"""Policy and side effects for anonymous identity disclosure."""

from datetime import timedelta

from django.utils import timezone

from accounts.models import Notification, Role, SystemSettings, User
from audit.services import client_ip, record
from disclosure.models import (
    DisclosureAccessLog,
    DisclosureRequest,
    DisclosureStatus,
)
from reports.models import ReportType
from reports.permissions import can_view_report

APPROVER_ROLES = {Role.ADMIN, Role.COORDINATOR}


def is_approver(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and user.role in APPROVER_ROLES
        and user.safeguarding_approver
    )


def can_request(user, report):
    """An approver with report access may ask to reveal an anonymous reporter."""
    return (
        is_approver(user)
        and report.report_type == ReportType.ANONYMOUS
        and can_view_report(user, report)
    )


def can_decide(user, disclosure):
    """Two-person rule: the requester can never approve their own request."""
    return (
        is_approver(user)
        and disclosure.status == DisclosureStatus.PENDING
        and disclosure.requested_by_id != user.pk
        and can_view_report(user, disclosure.report)
    )


def can_view_identity(user, disclosure):
    """Only the two named people, only while the approval window is open."""
    if not is_approver(user):
        return False
    if not disclosure.is_active:
        return False
    if user.pk not in {disclosure.requested_by_id, disclosure.decided_by_id}:
        return False
    return can_view_report(user, disclosure.report)


def active_request_for(report):
    for disclosure in report.disclosure_requests.all():
        if disclosure.is_active:
            return disclosure
    return None


def pending_request_for(report):
    return report.disclosure_requests.filter(status=DisclosureStatus.PENDING).first()


def notify(user, kind, title, body="", report=None):
    if user is None:
        return
    Notification.objects.create(
        user=user,
        kind=kind,
        title=title[:180],
        body=body[:500],
        report=report,
    )


def notify_approvers(kind, title, body, report, exclude_pk=None):
    people = User.objects.filter(
        role__in=APPROVER_ROLES,
        safeguarding_approver=True,
        is_active=True,
        deleted_at__isnull=True,
    )
    if exclude_pk:
        people = people.exclude(pk=exclude_pk)
    for person in people:
        notify(person, kind, title, body, report)


def log_identity_access(disclosure, user, request):
    entry = DisclosureAccessLog.objects.create(
        disclosure=disclosure,
        user=user,
        user_name=user.display_name,
        user_account=user.username,
        ip_address=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
    )
    record(
        "disclosure.identity_viewed",
        actor=user,
        target=disclosure.report,
        request=request,
        disclosure=disclosure.pk,
        access_log=entry.pk,
    )
    # Keep both parties aware that the exception was actually used.
    for person in {disclosure.requested_by, disclosure.decided_by}:
        if person is not None and person.pk != user.pk:
            notify(
                person,
                Notification.Kind.DISCLOSURE_ACCESS,
                f"Identity revealed for report {disclosure.report.report_number}",
                f"{user.display_name} opened the approved identity disclosure.",
                disclosure.report,
            )
    return entry


def approve(disclosure, approver, note, request):
    settings_obj = SystemSettings.load()
    disclosure.status = DisclosureStatus.APPROVED
    disclosure.decided_by = approver
    disclosure.decided_by_name = approver.display_name
    disclosure.decided_by_account = approver.username
    disclosure.decision_note = note
    disclosure.decided_at = timezone.now()
    disclosure.access_expires_at = timezone.now() + timedelta(
        hours=settings_obj.disclosure_access_hours
    )
    disclosure.save(
        update_fields=[
            "status", "decided_by", "decided_by_name", "decided_by_account",
            "decision_note", "decided_at", "access_expires_at", "updated_at",
        ]
    )
    record(
        "disclosure.approved",
        actor=approver,
        target=disclosure.report,
        request=request,
        disclosure=disclosure.pk,
        requested_by=disclosure.requested_by_id,
        access_expires_at=disclosure.access_expires_at.isoformat(),
        note=note,
    )
    notify(
        disclosure.requested_by,
        Notification.Kind.DISCLOSURE_DECISION,
        f"Identity disclosure approved for report {disclosure.report.report_number}",
        f"Access is open until {disclosure.access_expires_at:%Y-%m-%d %H:%M}.",
        disclosure.report,
    )
    return disclosure


def deny(disclosure, approver, note, request):
    disclosure.status = DisclosureStatus.DENIED
    disclosure.decided_by = approver
    disclosure.decided_by_name = approver.display_name
    disclosure.decided_by_account = approver.username
    disclosure.decision_note = note
    disclosure.decided_at = timezone.now()
    disclosure.save(
        update_fields=[
            "status", "decided_by", "decided_by_name", "decided_by_account",
            "decision_note", "decided_at", "updated_at",
        ]
    )
    record(
        "disclosure.denied",
        actor=approver,
        target=disclosure.report,
        request=request,
        disclosure=disclosure.pk,
        requested_by=disclosure.requested_by_id,
        note=note,
    )
    notify(
        disclosure.requested_by,
        Notification.Kind.DISCLOSURE_DECISION,
        f"Identity disclosure denied for report {disclosure.report.report_number}",
        note or "A second approver declined the request.",
        disclosure.report,
    )
    return disclosure


def revoke(disclosure, user, reason, request):
    disclosure.status = DisclosureStatus.REVOKED
    disclosure.revoked_by = user
    disclosure.revoked_by_name = user.display_name
    disclosure.revoked_at = timezone.now()
    disclosure.revoke_reason = reason
    disclosure.save(
        update_fields=[
            "status", "revoked_by", "revoked_by_name", "revoked_at",
            "revoke_reason", "updated_at",
        ]
    )
    record(
        "disclosure.revoked",
        actor=user,
        target=disclosure.report,
        request=request,
        disclosure=disclosure.pk,
        reason=reason,
    )
    for person in {disclosure.requested_by, disclosure.decided_by}:
        if person is not None and person.pk != user.pk:
            notify(
                person,
                Notification.Kind.DISCLOSURE_REVOKED,
                f"Identity disclosure revoked for report {disclosure.report.report_number}",
                reason or "Access was closed early.",
                disclosure.report,
            )
    return disclosure
