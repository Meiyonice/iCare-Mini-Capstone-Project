"""Role gates and object-level access rules for reports."""

from django.db.models import Q
from rest_framework.permissions import BasePermission

from accounts.models import Role
from reports.models import Report, ReportType


class IsStudent(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.STUDENT


class IsStaffMember(BasePermission):
    """School personnel or administrator."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in {
            Role.PERSONNEL,
            Role.ADMIN,
        }


class IsAdministrator(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.ADMIN


def scoped_reports(user, queryset=None):
    """Reports this staff member may see at all."""
    queryset = queryset if queryset is not None else Report.objects.all()
    if user.role == Role.PERSONNEL:
        return queryset.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
    return queryset


def can_view_report(user, report):
    """
    Student: own reports only.
    Personnel: reports assigned to them, plus the unassigned queue.
    Administrator: everything.
    """
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.PERSONNEL:
        return report.assigned_to_id in (None, user.pk)
    return report.submitted_by_id == user.pk


def can_manage_report(user, report):
    """Changing status / posting a student-visible reply requires assignment."""
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.PERSONNEL:
        return report.assigned_to_id == user.pk
    return False


def reporter_payload(report):
    """
    The only place a staff payload learns anything about who reported.

    Anonymous reports return a label and nothing else — no user object, no
    username, no student ID. Keeping this in one function means there is a
    single place to audit.
    """
    if report.report_type == ReportType.ANONYMOUS:
        return {"label": "Anonymous student", "name": None, "student_id": None}

    user = report.submitted_by
    return {
        "label": user.display_name,
        "name": user.display_name,
        "student_id": user.student_record.student_id if user.student_record else None,
    }
