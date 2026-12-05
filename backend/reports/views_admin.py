"""Dashboard statistics, coordinator oversight and category management."""

from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Min, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, STAFF_ROLES, SystemSettings, User
from accounts.permissions import has_permission, role_codenames
from audit.services import record
from reports.models import (
    AssignmentAction,
    AssignmentStatus,
    Category,
    Priority,
    Report,
    ReportAssignment,
    ReportStatus,
    ReportTransfer,
    ReportType,
    TransferStatus,
)
from reports.permissions import (
    IsAdministrator,
    IsCoordinatorOrAdmin,
    IsStaffMember,
    require_permission,
    scoped_reports,
)
from reports.serializers import (
    CategorySerializer,
    CategoryWriteSerializer,
    ReportAssignmentSerializer,
    ReportTransferSerializer,
    StaffReportListSerializer,
)

OPEN_STATUSES = [
    ReportStatus.SUBMITTED,
    ReportStatus.UNDER_REVIEW,
    ReportStatus.IN_PROGRESS,
    ReportStatus.AWAITING_INFO,
]


class ReportStatsView(APIView):
    """Report analytics. Personnel see their scope, admins see everything."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        require_permission(
            request.user,
            "dashboard.view_report_stats",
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


def _claim_capable_ids():
    claim_roles = [role for role in STAFF_ROLES if "reports.claim" in role_codenames(role)]
    return set(
        User.objects.filter(
            role__in=claim_roles, is_active=True, deleted_at__isnull=True
        ).values_list("pk", flat=True)
    )


def _reports_without_eligible_claimer(unassigned_ids):
    """Reports where every person who could claim them is named in them.

    Computed with three queries rather than one per report, so the oversight
    dashboard stays usable with a full caseload.
    """
    if not unassigned_ids:
        return []
    claimers = _claim_capable_ids()
    if not claimers:
        return list(unassigned_ids)

    excluded = defaultdict(set)
    through = Report.involved_staff.through
    for report_id, user_id in through.objects.filter(
        report_id__in=unassigned_ids
    ).values_list("report_id", "user_id"):
        excluded[report_id].add(user_id)

    return [
        report_id
        for report_id in unassigned_ids
        if not (claimers - excluded[report_id])
    ]


class CoordinatorOverviewView(APIView):
    """Triage and oversight queues for coordinators (admins may also view).

    Oversight never becomes a second assignment queue: the ordinary workflow is
    still claiming from the pool. This view exists to notice problems — cases
    nobody took, handlers who released repeatedly, transfers stuck waiting, and
    reports no eligible person is left to handle.
    """

    permission_classes = [IsCoordinatorOrAdmin]

    def get(self, request):
        settings_obj = SystemSettings.load()
        now = timezone.now()
        ack_cutoff = now - timedelta(hours=settings_obj.acknowledge_within_hours)
        follow_cutoff = now - timedelta(hours=settings_obj.followup_within_hours)
        recent_cutoff = now - timedelta(days=30)

        base = scoped_reports(request.user).select_related("category", "assigned_to")
        open_qs = base.exclude(status__in=[ReportStatus.RESOLVED, ReportStatus.CLOSED])
        unassigned = open_qs.filter(assigned_to__isnull=True)
        awaiting_ack = open_qs.filter(
            assigned_to__isnull=False, acknowledged_at__isnull=True
        )
        overdue_ack = awaiting_ack.filter(assigned_at__lt=ack_cutoff)
        overdue_follow = open_qs.filter(last_activity_at__lt=follow_cutoff)
        critical = open_qs.filter(priority__in=[Priority.CRITICAL, Priority.HIGH])
        long_unassigned = unassigned.filter(created_at__lt=follow_cutoff)

        pending_transfers = (
            ReportTransfer.objects.filter(
                report__in=base, status=TransferStatus.PENDING
            )
            .select_related("report", "from_user", "to_user", "requested_by")
            .order_by("created_at")
        )

        released_recently = (
            ReportAssignment.objects.filter(
                report__in=base,
                action=AssignmentAction.RELEASE,
                created_at__gte=recent_cutoff,
            )
            .select_related("report", "from_user", "assigned_by")
            .order_by("-created_at")
        )

        unassigned_ids = list(unassigned.values_list("pk", flat=True))
        requires_independent_ids = _reports_without_eligible_claimer(unassigned_ids)
        requires_independent = base.filter(pk__in=requires_independent_ids)

        workload = (
            User.objects.filter(
                role__in=STAFF_ROLES,
                is_active=True,
                deleted_at__isnull=True,
            )
            .annotate(
                open_cases=Count(
                    "reports_assigned",
                    filter=Q(reports_assigned__status__in=OPEN_STATUSES),
                    distinct=True,
                ),
                resolved_cases=Count(
                    "reports_assigned",
                    filter=Q(reports_assigned__status=ReportStatus.RESOLVED),
                    distinct=True,
                ),
                released_cases=Count(
                    "assignments_ended",
                    filter=Q(
                        assignments_ended__action=AssignmentAction.RELEASE,
                        assignments_ended__created_at__gte=recent_cutoff,
                    ),
                    distinct=True,
                ),
                transfers_accepted=Count(
                    "assignments_made",
                    filter=Q(
                        assignments_made__action=AssignmentAction.TRANSFER_ACCEPT,
                        assignments_made__created_at__gte=recent_cutoff,
                    ),
                    distinct=True,
                ),
                oldest_open_at=Min(
                    "reports_assigned__assigned_at",
                    filter=Q(reports_assigned__status__in=OPEN_STATUSES),
                ),
            )
            .order_by("-open_cases", "full_name")
        )

        # Staff activity is shown as counts, never as a verdict. A single number
        # cannot say whether a handler is neglecting a case.
        staff_activity = [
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
                "resolved_cases": person.resolved_cases,
                "released_cases_30d": person.released_cases,
                "transfers_accepted_30d": person.transfers_accepted,
                # Age of the oldest case still open, not an average of nothing.
                "oldest_open_case_days": (
                    round((now - person.oldest_open_at).total_seconds() / 86400, 1)
                    if person.oldest_open_at
                    else None
                ),
            }
            for person in workload
        ]

        recent_assignments = (
            ReportAssignment.objects.filter(report__in=base)
            .select_related("report", "from_user", "to_user", "assigned_by")[:12]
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
                    "pending_transfers": pending_transfers.count(),
                    "released_last_30_days": released_recently.count(),
                    "long_unassigned": long_unassigned.count(),
                    "requires_independent_assignment": requires_independent.count(),
                    "assigned": open_qs.filter(assigned_to__isnull=False).count(),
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
                "long_unassigned": StaffReportListSerializer(
                    long_unassigned.order_by("created_at")[:10],
                    many=True,
                    context=context,
                ).data,
                "requires_intervention": StaffReportListSerializer(
                    requires_independent.order_by("created_at")[:10],
                    many=True,
                    context=context,
                ).data,
                "critical": StaffReportListSerializer(
                    critical.order_by("-created_at")[:10], many=True, context=context
                ).data,
                "pending_transfers": ReportTransferSerializer(
                    pending_transfers[:20], many=True, context=context
                ).data,
                "released": [
                    {
                        "id": row.pk,
                        "report": row.report_id,
                        "reference": f"#{row.report.report_number}",
                        "title": row.report.title,
                        "released_by": row.assigned_by.display_name
                        if row.assigned_by
                        else row.from_user.display_name
                        if row.from_user
                        else None,
                        "reason": row.reason,
                        "created_at": row.created_at,
                    }
                    for row in released_recently[:15]
                ],
                "recent_assignments": ReportAssignmentSerializer(
                    recent_assignments, many=True
                ).data,
                "staff_activity": staff_activity,
                "workload": staff_activity,
                "sla": {
                    "acknowledge_within_hours": settings_obj.acknowledge_within_hours,
                    "followup_within_hours": settings_obj.followup_within_hours,
                },
                "capabilities": {
                    "can_view_workload": has_permission(
                        request.user, "oversight.view_workload"
                    ),
                    "can_view_pending_transfers": has_permission(
                        request.user, "oversight.view_pending_transfers"
                    ),
                    "can_reassign": has_permission(request.user, "oversight.reassign"),
                    "can_request_update": has_permission(
                        request.user, "oversight.request_updates"
                    ),
                    "can_escalate": has_permission(
                        request.user, "investigation.escalate"
                    ),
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
