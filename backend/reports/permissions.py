"""Centralized report-access authorization.

Every endpoint that can expose a report — list, detail, attachment, conversation,
history, search, oversight, notification — resolves access through this module.
That is deliberate: a new view that forgets to call it will be caught by the
tests rather than by a leak.

Two independent systems meet here and they are not interchangeable:

* **Role permissions** (``accounts.permissions``) say what a *role* may generally
  do.
* **Report exclusions** (``Report.involved_staff``) say what a *specific person*
  may never see, in *this one report*.

Exclusions are evaluated first and always win, including for administrators and
coordinators. There is no superuser bypass in the application access flow.
"""

from django.db.models import Q
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from accounts.models import Role, STAFF_ROLES, User
from accounts.permissions import has_permission
from reports.models import (
    Report,
    ReportStatus,
    ReportTransfer,
    ReportType,
    TransferStatus,
)

OPEN_STATUSES = [
    ReportStatus.SUBMITTED,
    ReportStatus.UNDER_REVIEW,
    ReportStatus.IN_PROGRESS,
    ReportStatus.AWAITING_INFO,
]


class IsStudent(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.STUDENT


class IsStaffMember(BasePermission):
    """Staff, coordinator or administrator."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in STAFF_ROLES


class IsCoordinatorOrAdmin(BasePermission):
    """Triage and assignment authority."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in {
            Role.COORDINATOR,
            Role.ADMIN,
        }


class IsAdministrator(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.ADMIN


def require_permission(user, codename, message=None):
    """Gate one action on a role permission, with a readable refusal."""
    if not has_permission(user, codename):
        raise PermissionDenied(
            message or "Your role does not include this action."
        )


def is_excluded(user, report):
    """True when this person is named as part of the concern itself.

    This is the hard confidentiality rule. It applies to staff, coordinators and
    administrators alike, and it is checked before any role permission.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    if user.role not in STAFF_ROLES:
        return False
    # Use the prefetched list when the caller loaded one: a staff detail payload
    # asks this question several times, and it must not be several queries.
    cache = getattr(report, "_prefetched_objects_cache", None) or {}
    prefetched = cache.get("involved_staff")
    if prefetched is not None:
        return any(person.pk == user.pk for person in prefetched)
    return report.involved_staff.filter(pk=user.pk).exists()


# Kept for the existing call sites and tests: the old name reads as "this person
# has a conflict of interest", which is the same rule.
has_conflict = is_excluded


def has_pending_transfer(report, user):
    """True when this report is currently offered to this person.

    An offer is a reason to open a report: a recipient has to read the case
    before deciding whether to take it. It is *not* a reason to manage it —
    ownership, status changes and messages still follow ``assigned_to``.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    # The detail payload prefetches transfers; reuse that instead of a query.
    cache = getattr(report, "_prefetched_objects_cache", None) or {}
    prefetched = cache.get("transfers")
    if prefetched is not None:
        return any(
            transfer.status == TransferStatus.PENDING
            and transfer.to_user_id == user.pk
            for transfer in prefetched
        )
    return ReportTransfer.objects.filter(
        report=report, to_user=user, status=TransferStatus.PENDING
    ).exists()


def excluded_report_ids(user):
    """Ids of reports this person must never touch, as a subquery-friendly set."""
    return Report.objects.filter(involved_staff=user).values_list("pk", flat=True)


def eligible_claimers(report, queryset=None):
    """Active staff who could legitimately take this report.

    Used to detect the case where every otherwise-eligible person is excluded.
    """
    from accounts.permissions import role_codenames

    claim_roles = [role for role in STAFF_ROLES if "reports.claim" in role_codenames(role)]
    base = queryset if queryset is not None else User.objects.all()
    return base.filter(
        role__in=claim_roles,
        is_active=True,
        deleted_at__isnull=True,
    ).exclude(reports_involved_in=report)


def needs_independent_assignment(report):
    """Unassigned, open, and nobody eligible is left to claim it."""
    if report.assigned_to_id or report.status not in OPEN_STATUSES:
        return False
    return not eligible_claimers(report).exists()


def scoped_reports(user, queryset=None):
    """Reports this staff member may see at all.

    Exclusions are applied first and unconditionally, then the role's own scope.
    """
    queryset = queryset if queryset is not None else Report.objects.all()
    queryset = queryset.exclude(involved_staff=user)

    if user.role == Role.STUDENT:
        return queryset.filter(submitted_by=user)

    if not has_permission(user, "reports.view_details"):
        return queryset.none()

    if user.role == Role.ADMIN:
        return queryset

    if user.role == Role.COORDINATOR:
        # Oversight needs the whole caseload; without it a coordinator is scoped
        # like any other member of staff rather than silently seeing everything.
        if has_permission(user, "oversight.monitor_assignments"):
            return queryset
        condition = Q()
        if has_permission(user, "reports.view_assigned"):
            condition |= Q(assigned_to=user)
        if has_permission(user, "reports.view_unassigned"):
            condition |= Q(assigned_to__isnull=True)
        if has_permission(user, "reports.view_assigned"):
            # A report offered to this person belongs in their lists too, so the
            # detail page and the list agree about what they can open.
            condition |= Q(
                transfers__to_user=user,
                transfers__status=TransferStatus.PENDING,
            )
        return queryset.filter(condition) if condition else queryset.none()

    # Personnel.
    condition = Q()
    if has_permission(user, "reports.view_assigned"):
        condition |= Q(assigned_to=user)
        condition |= Q(
            transfers__to_user=user,
            transfers__status=TransferStatus.PENDING,
        )
    if has_permission(user, "reports.view_unassigned"):
        condition |= Q(assigned_to__isnull=True)
    return queryset.filter(condition) if condition else queryset.none()


def can_view_report(user, report):
    """Can this person open *this* report?

    Student: own reports only.
    Staff: reports assigned to them, plus the pool if their role may see it.
    Coordinator: the whole caseload when oversight is enabled.
    Administrator: everything.
    Anyone named in the report is excluded from all of the above.
    """
    if is_excluded(user, report):
        return False

    if user.role == Role.STUDENT:
        return report.submitted_by_id == user.pk

    if not has_permission(user, "reports.view_details"):
        return False

    if user.role == Role.ADMIN:
        return True

    if user.role == Role.COORDINATOR and has_permission(
        user, "oversight.monitor_assignments"
    ):
        return True

    if report.assigned_to_id == user.pk:
        return has_permission(user, "reports.view_assigned")
    if has_pending_transfer(report, user):
        # The report is offered to this person right now. They must be able to
        # read it to decide; every write still requires ownership.
        return has_permission(user, "reports.view_assigned")
    if report.assigned_to_id is None:
        return has_permission(user, "reports.view_unassigned")
    return False


def can_claim_report(user, report):
    if is_excluded(user, report):
        return False
    if not has_permission(user, "reports.claim"):
        return False
    return report.assigned_to_id is None and report.status in OPEN_STATUSES


def can_manage_report(user, report):
    """Changing status / posting a student-visible reply requires assignment."""
    if is_excluded(user, report):
        return False
    if not has_permission(user, "investigation.update_status"):
        return False
    if user.role == Role.ADMIN:
        return True
    if user.role in {Role.PERSONNEL, Role.COORDINATOR}:
        return report.assigned_to_id == user.pk
    return False


def reporter_payload(report, viewer=None):
    """
    The only place a staff payload learns anything about who reported.

    Anonymous reports return a label and nothing else. A confidential report
    reveals the student's name and student ID only to an administrator or to
    the staff member it is assigned to — the unassigned pool sees enough to
    triage the concern without learning who wrote it.
    """
    if report.report_type == ReportType.ANONYMOUS:
        return {"label": "Anonymous student", "name": None, "student_id": None}

    user = report.submitted_by
    can_identify = False
    if viewer is not None and getattr(viewer, "is_authenticated", False):
        can_identify = viewer.role == Role.ADMIN or (
            viewer.role in {Role.PERSONNEL, Role.COORDINATOR}
            and report.assigned_to_id == viewer.pk
        )

    if not can_identify:
        return {
            "label": "Confidential student",
            "name": None,
            "student_id": None,
            "note": "Identity is revealed to the assigned case handler.",
        }

    return {
        "label": user.display_name,
        "name": user.display_name,
        "student_id": user.student_record.student_id if user.student_record else None,
    }
