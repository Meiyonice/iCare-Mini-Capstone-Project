"""Department coordination.

A case belongs to one office. When it needs another office — because the concern
also falls under them, or because a decision needs their records — the lead
office asks that office to coordinate. The invitation is a row with status
``pending``; only accepting turns it into access.

Rules this module enforces, all in one place:

* only the lead office (or an administrator) may invite;
* an office that is already involved, or already invited, cannot be invited
  again (a partial unique constraint backs this up);
* only the invited office may answer its own invitation;
* accepting grants read and conversation access and nothing else — ownership,
  status changes and priority stay with the lead office;
* declining keeps the record, so "we were asked and said no" is visible.
"""

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from accounts.departments import Department, label as department_label
from audit.services import record
from reports.models import (
    DepartmentRole,
    InvolvementStatus,
    Report,
    ReportDepartment,
)
from reports.notifications import notify, notify_department
from reports.permissions import (
    can_decide_coordination,
    can_request_coordination,
    department_of,
    is_owner_department,
)


class CoordinationConflict(APIException):
    """HTTP 409: the request cannot be answered because state moved on."""

    status_code = 409
    default_detail = "This coordination request has already been answered."
    default_code = "conflict"


def _existing_open(report, department):
    return ReportDepartment.objects.filter(
        report=report,
        department=department,
        status__in=[InvolvementStatus.ACTIVE, InvolvementStatus.PENDING],
    ).first()


def request_coordination(user, report, department, reason, request=None):
    """Ask another office to coordinate on this report."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Say why this office needs to be involved."})
    if department not in dict(Department.choices):
        raise ValidationError({"department": "Choose one of the school's offices."})
    if not can_request_coordination(user, report):
        raise PermissionDenied(
            "Only the office responsible for this report can request coordination."
        )
    if department == report.owning_department:
        raise ValidationError(
            {"department": "That is already the office responsible for this report."}
        )

    existing = _existing_open(report, department)
    if existing is not None:
        if existing.status == InvolvementStatus.PENDING:
            raise CoordinationConflict(
                f"{department_label(department)} has already been asked to coordinate."
            )
        raise CoordinationConflict(
            f"{department_label(department)} is already involved in this report."
        )

    try:
        with transaction.atomic():
            involvement = ReportDepartment.objects.create(
                report=report,
                department=department,
                role=DepartmentRole.COORDINATING,
                status=InvolvementStatus.PENDING,
                requested_by=user,
                reason=reason[:255],
            )
            record(
                "report.coordination_requested",
                actor=user,
                target=report,
                request=request,
                department=department,
                reason=reason[:255],
            )
    except IntegrityError as exc:
        raise CoordinationConflict(
            "That office is already involved or already invited."
        ) from exc

    notify_department(
        department,
        "coordination_requested",
        f"{department_label(report.owning_department)} asked for help on report "
        f"{report.report_number}",
        reason,
        report,
    )
    return involvement


def accept_coordination(user, involvement, note="", request=None):
    if not can_decide_coordination(user, involvement):
        raise PermissionDenied(
            "Only the invited office can accept this coordination request."
        )

    now = timezone.now()
    updated = ReportDepartment.objects.filter(
        pk=involvement.pk, status=InvolvementStatus.PENDING
    ).update(
        status=InvolvementStatus.ACTIVE,
        decided_at=now,
        decided_by=user,
        decision_note=(note or "")[:255],
    )
    if updated != 1:
        raise CoordinationConflict()
    involvement.refresh_from_db()

    record(
        "report.coordination_accepted",
        actor=user,
        target=involvement.report,
        request=request,
        department=involvement.department,
        note=(note or "")[:255],
    )
    # The office that asked hears the answer; the reporter is not told which
    # offices are talking, only that the case moved on.
    if involvement.requested_by_id:
        notify(
            involvement.requested_by,
            "coordination_accepted",
            f"{department_label(involvement.department)} joined report "
            f"{involvement.report.report_number}",
            note or "They can now read the report and take part in its conversation.",
            involvement.report,
        )
    return involvement


def decline_coordination(user, involvement, note="", request=None):
    if not can_decide_coordination(user, involvement):
        raise PermissionDenied(
            "Only the invited office can decline this coordination request."
        )

    now = timezone.now()
    updated = ReportDepartment.objects.filter(
        pk=involvement.pk, status=InvolvementStatus.PENDING
    ).update(
        status=InvolvementStatus.DECLINED,
        decided_at=now,
        decided_by=user,
        decision_note=(note or "")[:255],
    )
    if updated != 1:
        raise CoordinationConflict()
    involvement.refresh_from_db()

    record(
        "report.coordination_declined",
        actor=user,
        target=involvement.report,
        request=request,
        department=involvement.department,
        note=(note or "")[:255],
    )
    if involvement.requested_by_id:
        notify(
            involvement.requested_by,
            "coordination_declined",
            f"{department_label(involvement.department)} declined report "
            f"{involvement.report.report_number}",
            note or "The report stays with your office.",
            involvement.report,
        )
    return involvement


def cancel_coordination(user, involvement, note="", request=None):
    """The lead office withdraws an invitation nobody has answered yet."""
    report = involvement.report
    if involvement.status != InvolvementStatus.PENDING:
        raise CoordinationConflict()
    if not (
        user.role == "admin"
        or is_owner_department(user, report)
        or involvement.requested_by_id == user.pk
    ):
        raise PermissionDenied("Only the requesting office can withdraw this request.")

    involvement.delete()
    record(
        "report.coordination_cancelled",
        actor=user,
        target=report,
        request=request,
        department=involvement.department,
        note=(note or "")[:255],
    )
    return involvement


def setup_involvements(report, owning, involved, actor=None):
    """Create the involvement rows chosen by the routing rules.

    Called once, in the same transaction that creates the report, so a report is
    never readable by an office it was not routed to. A Dean's Office case is
    the Dean's Office's alone, whatever list the caller passes.
    """
    rows = []
    codes = [owning] if owning == Department.DEANS else (involved or [owning])
    for code in codes:
        rows.append(
            ReportDepartment.objects.create(
                report=report,
                department=code,
                role=(
                    DepartmentRole.OWNER
                    if code == owning
                    else DepartmentRole.COORDINATING
                ),
                status=InvolvementStatus.ACTIVE,
            )
        )
    return rows


def other_departments(report):
    """Offices that could still be invited: everything not already on the case."""
    taken = set(
        ReportDepartment.objects.filter(
            report=report,
            status__in=[InvolvementStatus.ACTIVE, InvolvementStatus.PENDING],
        ).values_list("department", flat=True)
    )
    return [
        {"code": code, "name": label, "is_owner": code == report.owning_department}
        for code, label in Department.choices
        if code not in taken
    ]
