"""Centralized report-access authorization.

Every endpoint that can expose a report — list, detail, attachment, conversation,
history, stats, notification link — resolves access through this module, so a
new view that forgets to ask cannot quietly publish a report.

Two independent ideas meet here:

* **Capability** (``accounts.permissions``) — what a *role* may do at all.
* **Department scope** — which *reports* an account may do it to.

An anonymous reporter's identity is not part of any of this: staff payloads never
contain it, and there is no endpoint, role or approval path that reveals it.
"""

from django.db.models import Q
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from accounts.models import Role, User
from accounts.permissions import has_permission
from reports.models import (
    InvolvementStatus,
    OPEN_STATUSES,
    Report,
    ReportType,
)


class IsStudent(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.STUDENT


class IsStaffMember(BasePermission):
    """Department personnel or an administrator."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in {
            Role.PERSONNEL,
            Role.ADMIN,
        }


class IsAdministrator(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.ADMIN


def require_permission(user, codename, message=None):
    """Gate one action on a role capability, with a readable refusal."""
    if not has_permission(user, codename):
        raise PermissionDenied(message or "Your role does not include this action.")


def department_of(user):
    """The stored department code for an account, or an empty string."""
    return getattr(user, "department", "") or ""


def _active_codes(report):
    """Active department codes, reusing a prefetched list when there is one."""
    cache = getattr(report, "_prefetched_objects_cache", None) or {}
    prefetched = cache.get("involvements")
    if prefetched is not None:
        return {
            row.department
            for row in prefetched
            if row.status == InvolvementStatus.ACTIVE
        }
    return set(
        report.involvements.filter(status=InvolvementStatus.ACTIVE).values_list(
            "department", flat=True
        )
    )


def is_owner_department(user, report):
    """True when this account belongs to the office responsible for the case."""
    return (
        user.role in {Role.PERSONNEL, Role.ADMIN}
        and bool(department_of(user))
        and department_of(user) == report.owning_department
    )


def department_involved(user, report):
    """True when the account's office is actively involved (owner or accepted)."""
    code = department_of(user)
    return bool(code) and code in _active_codes(report)


def scoped_reports(user, queryset=None):
    """Reports this account may see at all."""
    queryset = queryset if queryset is not None else Report.objects.all()

    if user.role == Role.STUDENT:
        return queryset.filter(submitted_by=user)

    if not has_permission(user, "reports.view_details"):
        return queryset.none()

    if user.role == Role.ADMIN and has_permission(user, "reports.view_all"):
        return queryset

    code = department_of(user)
    if not code:
        # A personnel account without an office has no caseload. It is a
        # configuration mistake, not a reason to show everything.
        return queryset.none()
    return queryset.filter(
        involvements__department=code,
        involvements__status=InvolvementStatus.ACTIVE,
    ).distinct()


def can_view_report(user, report):
    """Can this account open *this* report?"""
    if not getattr(user, "is_authenticated", False):
        return False

    if user.role == Role.STUDENT:
        return report.submitted_by_id == user.pk

    if user.role == Role.ADMIN:
        return has_permission(user, "reports.view_all")

    if not has_permission(user, "reports.view_details"):
        return False
    return department_involved(user, report)


def can_update_status(user, report):
    """Status changes belong to the office responsible for the case."""
    if not can_view_report(user, report):
        return False
    if not has_permission(user, "reports.update_status"):
        return False
    return user.role == Role.ADMIN or is_owner_department(user, report)


def can_reply(user, report):
    """The reporter's thread is shared with every office actively on the case."""
    if not can_view_report(user, report):
        return False
    return has_permission(user, "reports.reply")


def can_add_internal_note(user, report):
    if not can_view_report(user, report):
        return False
    return has_permission(user, "reports.add_notes")


def can_request_coordination(user, report):
    """Only the lead office (or an administrator) invites another office."""
    if not can_view_report(user, report):
        return False
    if not has_permission(user, "reports.request_coordination"):
        return False
    if report.status not in OPEN_STATUSES:
        return False
    return user.role == Role.ADMIN or is_owner_department(user, report)


def can_decide_coordination(user, involvement):
    """Only the invited office answers its own invitation."""
    if involvement.status != InvolvementStatus.PENDING:
        return False
    if not has_permission(user, "reports.decide_coordination"):
        return False
    if user.role == Role.ADMIN:
        return True
    return department_of(user) == involvement.department


def reporter_payload(report, viewer=None):
    """The only place a staff payload learns anything about who reported.

    An anonymous report never reveals an identity — not to the assigned office,
    not to an administrator, not through any endpoint. A confidential report
    reveals the student to the office responsible for the case (and to an
    administrator); a coordinating office sees that a student reported without
    learning who.
    """
    if report.report_type == ReportType.ANONYMOUS:
        return {"label": "Anonymous student", "name": None, "student_id": None}

    user = report.submitted_by
    can_identify = False
    if viewer is not None and getattr(viewer, "is_authenticated", False):
        can_identify = viewer.role == Role.ADMIN or is_owner_department(viewer, report)

    if not can_identify:
        return {
            "label": "Confidential student",
            "name": None,
            "student_id": None,
            "note": "Identity is shared with the office responsible for this case.",
        }

    return {
        "label": user.display_name,
        "name": user.display_name,
        "student_id": user.student_record.student_id if user.student_record else None,
    }


def personnel_of(department_code, queryset=None):
    """Active personnel of one office."""
    base = queryset if queryset is not None else User.objects.all()
    return base.filter(
        role__in=[Role.PERSONNEL, Role.ADMIN],
        department=department_code,
        is_active=True,
        deleted_at__isnull=True,
    )


def pending_coordination_for(user, queryset=None):
    """Invitations addressed to this account's office that are still open."""
    code = department_of(user)
    if not code:
        return Report.objects.none()
    base = queryset if queryset is not None else Report.objects.all()
    return base.filter(
        involvements__department=code,
        involvements__status=InvolvementStatus.PENDING,
    ).distinct()


def header_search(queryset, term):
    """Search used by both report lists."""
    term = (term or "").strip()
    if not term:
        return queryset
    condition = (
        Q(title__icontains=term)
        | Q(description__icontains=term)
        | Q(categories__name__icontains=term)
    )
    digits = term.lstrip("#")
    if digits.isdigit():
        condition |= Q(report_number=int(digits))
    return queryset.filter(condition).distinct()
