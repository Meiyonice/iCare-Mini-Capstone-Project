"""Role gates and object-level access rules for reports."""

from django.db.models import Q
from rest_framework.permissions import BasePermission

from accounts.models import Role, STAFF_ROLES
from reports.models import Report, ReportType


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


def has_conflict(user, report):
    """True when this staff member is named as a subject of the report."""
    if not getattr(user, "is_authenticated", False):
        return False
    if user.role not in STAFF_ROLES:
        return False
    return report.involved_staff.filter(pk=user.pk).exists()


def scoped_reports(user, queryset=None):
    """Reports this staff member may see at all."""
    queryset = queryset if queryset is not None else Report.objects.all()
    # Conflict-of-interest exclusion applies to everyone, including admins.
    queryset = queryset.exclude(involved_staff=user)
    if user.role == Role.PERSONNEL:
        return queryset.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
    # Coordinators need the whole caseload to triage and balance workload.
    return queryset


def can_view_report(user, report):
    """
    Student: own reports only.
    Staff: reports assigned to them, plus the unassigned queue.
    Coordinator: the whole caseload, for triage.
    Administrator: everything.
    Anyone named as the subject of the report is excluded.
    """
    if user.role in {Role.ADMIN, Role.COORDINATOR}:
        return not has_conflict(user, report)
    if user.role == Role.PERSONNEL:
        return report.assigned_to_id in (None, user.pk) and not has_conflict(user, report)
    return report.submitted_by_id == user.pk


def can_manage_report(user, report):
    """Changing status / posting a student-visible reply requires assignment."""
    if has_conflict(user, report):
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
    the staff member it is assigned to — the unassigned queue sees enough to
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
