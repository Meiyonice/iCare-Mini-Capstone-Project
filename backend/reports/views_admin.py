"""Dashboard statistics and administrator oversight.

Personnel see the numbers for their own office; an administrator sees every
office and the caseload each one is carrying. There is no separate coordinator
role any more: the oversight an office needs is either its own dashboard or the
administrator's overview.
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.departments import DEPARTMENT_CODES, Department, label as department_label
from audit.services import record
from accounts.models import Role, SystemSettings, User
from accounts.permissions import has_permission
from reports.models import (
    CLOSED_REPORT_STATUSES,
    OPEN_STATUSES,
    Category,
    CategoryDepartment,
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

        # Every active tag appears, including one no report uses yet: a tag
        # missing from the chart reads as a tag that does not exist. Counts are
        # taken over the same scoped queryset, so an office sees its own totals.
        category_counts = {
            row["categories__id"]: row["count"]
            for row in queryset.filter(categories__isnull=False)
            .values("categories__id")
            .annotate(count=Count("id", distinct=True))
        }
        categories = [
            {
                "name": category.name,
                "slug": category.slug,
                "count": category_counts.get(category.pk, 0),
            }
            for category in Category.objects.filter(is_active=True).order_by("order", "name")
        ]
        categories.sort(key=lambda row: (-row["count"], row["name"]))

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


def _routing_row(category):
    """One tag with its offices, in stored order (the first one owns)."""
    departments = category.departments
    counts = category.reports.aggregate(
        total=Count("id"),
        open=Count("id", filter=~Q(status__in=CLOSED_REPORT_STATUSES)),
    )
    return {
        "slug": category.slug,
        "name": category.name,
        "icon": category.icon,
        "departments": departments,
        "department_names": [department_label(code) for code in departments],
        "report_count": counts["total"],
        "open_count": counts["open"],
    }


class TagRoutingView(APIView):
    """Which offices each report tag routes to, for the administrator.

    Routing is configuration, so only an administrator may read the editable
    list; every other role keeps getting the resolved offices from the report
    and category endpoints.
    """

    permission_classes = [IsAdministrator]

    def get(self, request):
        require_permission(
            request.user,
            "settings.manage",
            "Your role cannot change report routing.",
        )
        categories = (
            Category.objects.filter(is_active=True)
            .prefetch_related("routing")
            .order_by("order", "name")
        )
        return Response(
            {
                "departments": [
                    {"code": code, "name": department_label(code)}
                    for code in DEPARTMENT_CODES
                ],
                "categories": [_routing_row(category) for category in categories],
            }
        )


class TagRoutingDetailView(APIView):
    """Replace one tag's offices.

    The body is ``{"departments": ["GUIDANCE", "OSAS"]}``: the first code owns
    the report, the rest coordinate. Reports that already exist keep the
    offices they were routed to, so an assignment change never rewrites
    history; it applies to reports submitted afterwards.
    """

    permission_classes = [IsAdministrator]

    def put(self, request, slug):
        require_permission(
            request.user,
            "settings.manage",
            "Your role cannot change report routing.",
        )
        category = get_object_or_404(Category, slug=slug)

        submitted = request.data.get("departments")
        if not isinstance(submitted, list):
            return Response(
                {"departments": ["Send a list of office codes."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        codes = []
        for raw in submitted:
            code = str(raw).strip().upper()
            if code not in DEPARTMENT_CODES:
                return Response(
                    {"departments": [f"{raw} is not a known office."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if code in codes:
                return Response(
                    {"departments": ["Each office can appear only once."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            codes.append(code)
        if not codes:
            return Response(
                {"departments": ["Choose at least one office."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # A tag the Dean's Office leads reaches the Dean's Office alone, so a
        # second office on it would be stored and then never used. Refuse the
        # change instead of saving a row that does nothing.
        if codes[0] == Department.DEANS and len(codes) > 1:
            return Response(
                {
                    "departments": [
                        "A tag the Dean's Office handles goes to the Dean's Office only. "
                        "Remove the other offices."
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        previous = category.departments
        with transaction.atomic():
            category.routing.all().delete()
            CategoryDepartment.objects.bulk_create(
                [
                    CategoryDepartment(
                        category=category, department=code, position=index
                    )
                    for index, code in enumerate(codes)
                ]
            )
        record(
            "tag.routing_updated",
            actor=request.user,
            target=category,
            request=request,
            previous=previous,
            current=codes,
        )

        category = (
            Category.objects.filter(pk=category.pk).prefetch_related("routing").get()
        )
        return Response(_routing_row(category))
