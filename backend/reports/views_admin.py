"""Dashboard statistics and category management."""

from datetime import timedelta

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, STAFF_ROLES, SystemSettings, User
from audit.services import record
from reports.models import Category, Priority, Report, ReportAssignment, ReportStatus, ReportType
from reports.permissions import IsAdministrator, IsCoordinatorOrAdmin, IsStaffMember, scoped_reports
from reports.serializers import (
    CategorySerializer,
    CategoryWriteSerializer,
    ReportAssignmentSerializer,
    StaffReportListSerializer,
)


class ReportStatsView(APIView):
    """Report analytics. Personnel see their scope, admins see everything."""

    permission_classes = [IsStaffMember]

    def get(self, request):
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
            {"name": row["category__name"], "count": row["count"]}
            for row in queryset.values("category__name")
            .annotate(count=Count("id"))
            .order_by("-count")[:8]
        ]

        recent = queryset.select_related("category", "assigned_to")[:6]

        settings_obj = SystemSettings.load()
        now = timezone.now()
        ack_cutoff = now - timedelta(hours=settings_obj.acknowledge_within_hours)
        follow_cutoff = now - timedelta(hours=settings_obj.followup_within_hours)
        open_qs = queryset.exclude(
            status__in=[ReportStatus.RESOLVED, ReportStatus.CLOSED]
        )
        by_priority = {
            row["priority"]: row["count"]
            for row in queryset.values("priority").annotate(count=Count("id"))
        }

        return Response(
            {
                "total": queryset.count(),
                "unassigned": queryset.filter(assigned_to__isnull=True).count(),
                "assigned_to_me": scoped_reports(request.user).filter(
                    assigned_to=request.user
                ).count(),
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
                "awaiting_acknowledgement": open_qs.filter(
                    assigned_to__isnull=False,
                    acknowledged_at__isnull=True,
                ).count(),
                "overdue_acknowledgement": open_qs.filter(
                    assigned_to__isnull=False,
                    acknowledged_at__isnull=True,
                    assigned_at__lt=ack_cutoff,
                ).count(),
                "overdue_followup": open_qs.filter(
                    last_activity_at__lt=follow_cutoff
                ).count(),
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
                "by_category": categories,
                "recent": StaffReportListSerializer(
                    recent, many=True, context={"request": request}
                ).data,
                "scope": (
                    "all"
                    if request.user.role in {Role.ADMIN, Role.COORDINATOR}
                    else "assigned_and_queue"
                ),
                "generated_at": timezone.now(),
            }
        )


class CoordinatorOverviewView(APIView):
    """Triage-focused queues for coordinators (administrators may also view)."""

    permission_classes = [IsCoordinatorOrAdmin]

    def get(self, request):
        settings_obj = SystemSettings.load()
        now = timezone.now()
        ack_cutoff = now - timedelta(hours=settings_obj.acknowledge_within_hours)
        follow_cutoff = now - timedelta(hours=settings_obj.followup_within_hours)

        base = scoped_reports(request.user).select_related("category", "assigned_to")
        open_qs = base.exclude(
            status__in=[ReportStatus.RESOLVED, ReportStatus.CLOSED]
        )
        unassigned = open_qs.filter(assigned_to__isnull=True)
        awaiting_ack = open_qs.filter(
            assigned_to__isnull=False, acknowledged_at__isnull=True
        )
        overdue_ack = awaiting_ack.filter(assigned_at__lt=ack_cutoff)
        overdue_follow = open_qs.filter(last_activity_at__lt=follow_cutoff)
        critical = open_qs.filter(priority__in=[Priority.CRITICAL, Priority.HIGH])

        recent_assignments = (
            ReportAssignment.objects.filter(report__in=base)
            .select_related("report", "from_user", "to_user", "assigned_by")[:12]
        )

        workload = (
            User.objects.filter(
                role__in=STAFF_ROLES,
                is_active=True,
                deleted_at__isnull=True,
            )
            .annotate(
                open_cases=Count(
                    "reports_assigned",
                    filter=Q(
                        reports_assigned__status__in=[
                            ReportStatus.SUBMITTED,
                            ReportStatus.UNDER_REVIEW,
                            ReportStatus.IN_PROGRESS,
                            ReportStatus.AWAITING_INFO,
                        ]
                    ),
                )
            )
            .order_by("-open_cases", "full_name")
        )

        context = {"request": request}
        return Response(
            {
                "counts": {
                    "awaiting_triage": unassigned.count(),
                    "unassigned": unassigned.count(),
                    "awaiting_acknowledgement": awaiting_ack.count(),
                    "overdue_acknowledgement": overdue_ack.count(),
                    "overdue_followup": overdue_follow.count(),
                    "critical_or_escalated": critical.count(),
                },
                "awaiting_triage": StaffReportListSerializer(
                    unassigned.order_by("created_at")[:10], many=True, context=context
                ).data,
                "overdue_acknowledgement": StaffReportListSerializer(
                    overdue_ack.order_by("assigned_at")[:10], many=True, context=context
                ).data,
                "overdue_followup": StaffReportListSerializer(
                    overdue_follow.order_by("last_activity_at")[:10],
                    many=True,
                    context=context,
                ).data,
                "critical": StaffReportListSerializer(
                    critical.order_by("-created_at")[:10], many=True, context=context
                ).data,
                "recent_assignments": ReportAssignmentSerializer(
                    recent_assignments, many=True
                ).data,
                "workload": [
                    {
                        "id": person.pk,
                        "username": person.username,
                        "full_name": person.display_name,
                        "role": person.role,
                        "role_label": person.get_role_display(),
                        "department": person.department,
                        "position": person.position,
                        "is_available": person.is_available,
                        "open_cases": person.open_cases,
                    }
                    for person in workload
                ],
                "sla": {
                    "acknowledge_within_hours": settings_obj.acknowledge_within_hours,
                    "followup_within_hours": settings_obj.followup_within_hours,
                },
                "generated_at": now,
            }
        )


class CategoryManageView(APIView):
    """Administrators manage the category list."""

    permission_classes = [IsAdministrator]

    def get(self, request):
        return Response(CategorySerializer(Category.objects.all(), many=True).data)

    def post(self, request):
        serializer = CategoryWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        slug = (request.data.get("slug") or slugify(name))[:120] or "category"
        base, suffix = slug, 2
        while Category.objects.filter(slug=slug).exists():
            slug = f"{base}-{suffix}"
            suffix += 1
        # `or` would turn an explicit order of 0 into "last", so check for None.
        order = serializer.validated_data.get("order")
        if order is None:
            order = Category.objects.count() + 1
        category = serializer.save(slug=slug, order=order)
        record("category.created", actor=request.user, target=category, request=request)
        return Response(CategorySerializer(category).data, status=status.HTTP_201_CREATED)


class CategoryManageDetailView(APIView):
    permission_classes = [IsAdministrator]

    def patch(self, request, pk):
        category = get_object_or_404(Category, pk=pk)
        serializer = CategoryWriteSerializer(category, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record("category.updated", actor=request.user, target=category, request=request,
               fields=sorted(request.data.keys()))
        return Response(CategorySerializer(category).data)

    def delete(self, request, pk):
        category = get_object_or_404(Category, pk=pk)
        if category.reports.exists():
            # Reports reference this category; deactivate instead of orphaning.
            category.is_active = False
            category.save(update_fields=["is_active"])
            record("category.deactivated", actor=request.user, target=category, request=request)
            return Response(
                {"detail": "This category is in use, so it was deactivated instead of deleted.",
                 "is_active": False}
            )
        category.delete()
        record("category.deleted", actor=request.user, request=request, pk=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
