"""Dashboard statistics and administrator oversight.

Personnel see the numbers for their own office; an administrator sees every
office and the caseload each one is carrying. There is no separate coordinator
role any more: the oversight an office needs is either its own dashboard or the
administrator's overview.
"""

from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.departments import DEPARTMENT_CODES, label as department_label
from accounts.models import Role, SystemSettings, User
from accounts.permissions import has_permission
from reports.models import (
    CLOSED_REPORT_STATUSES,
    OPEN_STATUSES,
    InvolvementStatus,
    Priority,
    Report,
    ReportDepartment,
    ReportStatus,
    ReportType,
)
from reports.permissions import (
    IsAdministrator,
    IsStaffMember,
    require_permission,
    scoped_reports,
)
from reports.serializers import (
    DepartmentInvolvementSerializer,
    StaffReportListSerializer,
)


class ReportStatsView(APIView):
    """Report analytics. Personnel see their scope, administrators see everything."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        require_permission(
            request.user,
            "dashboard.view",
            "Your role cannot view report statistics.",
        )
        queryset = scoped_reports(request.user)

        by_status = {
            row["status"]: row["count"]
            for row in queryset.values("status").annotate(count=Count("id"))
        }
        status_labels = dict(ReportStatus.choices)
        by_type = {
            row["report_type"]: row["count"]
            for row in queryset.values("report_type").annotate(count=Count("id"))
        }

        categories = [
            {"name": row["categories__name"], "slug": row["categories__slug"], "count": row["count"]}
            for row in queryset.values("categories__name", "categories__slug")
            .annotate(count=Count("id", distinct=True))
            .order_by("-count")[:8]
        ]

        by_department = [
            {
                "department": row["owning_department"],
                "label": department_label(row["owning_department"]),
                "count": row["count"],
            }
            for row in queryset.values("owning_department")
            .annotate(count=Count("id"))
            .order_by("-count")
        ]

        recent = queryset.prefetch_related("categories", "involvements")[:6]

        settings_obj = SystemSettings.load()
        now = timezone.now()
        response_cutoff = now - timedelta(hours=settings_obj.acknowledge_within_hours)
        follow_cutoff = now - timedelta(hours=settings_obj.followup_within_hours)
        open_qs = queryset.exclude(status__in=CLOSED_REPORT_STATUSES)
        by_priority = {
            row["priority"]: row["count"]
            for row in queryset.values("priority").annotate(count=Count("id"))
        }

        return Response(
            {
                "total": queryset.count(),
                "open": open_qs.count(),
                "submitted": by_status.get(ReportStatus.SUBMITTED, 0),
                "under_review": by_status.get(ReportStatus.UNDER_REVIEW, 0),
                "in_progress": by_status.get(ReportStatus.IN_PROGRESS, 0),
                "awaiting_info": by_status.get(ReportStatus.AWAITING_INFO, 0),
                "resolved": queryset.filter(status=ReportStatus.RESOLVED).count(),
                "closed": queryset.filter(status=ReportStatus.CLOSED).count(),
                # Reports with a student message newer than the last staff read.
                "awaiting_reply": queryset.filter(
                    messages__sender_role="student",
                    messages__read_by_staff_at__isnull=True,
                ).distinct().count(),
                # Still submitted and past the first-response target.
                "overdue_response": open_qs.filter(
                    status=ReportStatus.SUBMITTED, created_at__lt=response_cutoff
                ).count(),
                "overdue_followup": open_qs.filter(
                    last_activity_at__lt=follow_cutoff
                ).count(),
                "staff_involved": queryset.filter(staff_involved=True).count(),
                "critical": open_qs.filter(priority=Priority.CRITICAL).count(),
                "escalated": open_qs.filter(
                    priority__in=[Priority.CRITICAL, Priority.HIGH]
                ).count(),
                "by_status": [
                    {
                        "status": key,
                        "label": status_labels.get(key, key),
                        "count": by_status.get(key, 0),
                    }
                    for key in status_labels
                ],
                "by_type": {
                    "anonymous": by_type.get(ReportType.ANONYMOUS, 0),
                    "confidential": by_type.get(ReportType.CONFIDENTIAL, 0),
                },
                "by_priority": [
                    {
                        "priority": key,
                        "label": label,
                        "count": by_priority.get(key, 0),
                    }
                    for key, label in Priority.choices
                ],
                "by_category": [row for row in categories if row["name"]],
                "by_department": by_department,
                "recent": StaffReportListSerializer(
                    recent, many=True, context={"request": request}
                ).data,
                "scope": (
                    "all" if request.user.role == Role.ADMIN else "own_department"
                ),
                "department": request.user.department,
                "department_name": request.user.department_label,
                "generated_at": now,
            }
        )


class OversightOverviewView(APIView):
    """Administrator view of every office: load, overdue cases and invitations.

    Not a second work queue — the offices carry their own work. This is how the
    administrator notices an office falling behind, or an invitation nobody has
    answered, before a student has to chase it.
    """

    permission_classes = [IsAdministrator]

    def get(self, request):
        settings_obj = SystemSettings.load()
        now = timezone.now()
        response_cutoff = now - timedelta(hours=settings_obj.acknowledge_within_hours)
        follow_cutoff = now - timedelta(hours=settings_obj.followup_within_hours)

        base = Report.objects.all()
        open_qs = base.exclude(status__in=CLOSED_REPORT_STATUSES)

        departments = []
        for code in DEPARTMENT_CODES:
            office = open_qs.filter(owning_department=code)
            departments.append(
                {
                    "department": code,
                    "label": department_label(code),
                    "personnel": User.objects.filter(
                        role__in=[Role.PERSONNEL, Role.ADMIN],
                        department=code,
                        is_active=True,
                        deleted_at__isnull=True,
                    ).count(),
                    "open": office.count(),
                    "new": office.filter(status=ReportStatus.SUBMITTED).count(),
                    "overdue_response": office.filter(
                        status=ReportStatus.SUBMITTED, created_at__lt=response_cutoff
                    ).count(),
                    "overdue_followup": office.filter(
                        last_activity_at__lt=follow_cutoff
                    ).count(),
                    "coordinating": ReportDepartment.objects.filter(
                        department=code,
                        status=InvolvementStatus.ACTIVE,
                    )
                    .exclude(role="owner")
                    .count(),
                    "pending_invitations": ReportDepartment.objects.filter(
                        department=code, status=InvolvementStatus.PENDING
                    ).count(),
                }
            )

        pending = (
            ReportDepartment.objects.filter(status=InvolvementStatus.PENDING)
            .select_related("report", "requested_by")
            .order_by("created_at")
        )

        overdue = open_qs.filter(
            Q(status=ReportStatus.SUBMITTED, created_at__lt=response_cutoff)
            | Q(last_activity_at__lt=follow_cutoff)
        ).prefetch_related("categories", "involvements").order_by("created_at")[:15]

        context = {"request": request}
        return Response(
            {
                "counts": {
                    "open": open_qs.count(),
                    "new": open_qs.filter(status=ReportStatus.SUBMITTED).count(),
                    "overdue_response": open_qs.filter(
                        status=ReportStatus.SUBMITTED, created_at__lt=response_cutoff
                    ).count(),
                    "overdue_followup": open_qs.filter(
                        last_activity_at__lt=follow_cutoff
                    ).count(),
                    "staff_involved": open_qs.filter(staff_involved=True).count(),
                    "pending_coordination": pending.count(),
                    "coordinated_cases": ReportDepartment.objects.filter(
                        status=InvolvementStatus.ACTIVE
                    )
                    .exclude(role="owner")
                    .values("report")
                    .distinct()
                    .count(),
                },
                "departments": departments,
                "pending_coordination": DepartmentInvolvementSerializer(
                    pending[:15], many=True, context=context
                ).data,
                "overdue": StaffReportListSerializer(
                    overdue, many=True, context=context
                ).data,
                "targets": {
                    "acknowledge_within_hours": settings_obj.acknowledge_within_hours,
                    "followup_within_hours": settings_obj.followup_within_hours,
                },
                "can_view_workload": has_permission(request.user, "oversight.monitor"),
                "generated_at": now,
            }
        )
