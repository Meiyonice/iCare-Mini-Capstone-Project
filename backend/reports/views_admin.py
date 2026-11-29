"""Dashboard statistics and category management."""

from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from audit.services import record
from reports.models import Category, Report, ReportStatus, ReportType
from reports.permissions import IsAdministrator, IsStaffMember, scoped_reports
from reports.serializers import CategorySerializer, StaffReportListSerializer


class ReportStatsView(APIView):
    """Counts for the dashboard. Personnel see their scope, admins see everything."""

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

        recent = queryset.select_related("category", "assigned_to")[:5]

        return Response(
            {
                "total": queryset.count(),
                "unassigned": queryset.filter(assigned_to__isnull=True).count(),
                "assigned_to_me": Report.objects.filter(assigned_to=request.user).count(),
                "open": queryset.exclude(
                    status__in=[ReportStatus.RESOLVED, ReportStatus.CLOSED]
                ).count(),
                "resolved": queryset.filter(status=ReportStatus.RESOLVED).count(),
                "closed": queryset.filter(status=ReportStatus.CLOSED).count(),
                "awaiting_info": queryset.filter(
                    status=ReportStatus.AWAITING_INFO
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
                "by_category": categories,
                "recent": StaffReportListSerializer(
                    recent, many=True, context={"request": request}
                ).data,
                "scope": "all" if request.user.role == Role.ADMIN else "assigned_and_queue",
            }
        )


class CategoryManageView(APIView):
    """Administrators manage the category list."""

    permission_classes = [IsAdministrator]

    def get(self, request):
        return Response(CategorySerializer(Category.objects.all(), many=True).data)

    def post(self, request):
        name = (request.data.get("name") or "").strip()
        if not name:
            return Response(
                {"name": ["A category name is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if Category.objects.filter(name__iexact=name).exists():
            return Response(
                {"name": ["That category already exists."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        slug = (request.data.get("slug") or slugify(name))[:120]
        base, suffix = slug, 2
        while Category.objects.filter(slug=slug).exists():
            slug = f"{base}-{suffix}"
            suffix += 1

        category = Category.objects.create(
            name=name,
            slug=slug,
            icon=request.data.get("icon", "chat")[:40],
            order=request.data.get("order", Category.objects.count() + 1),
            is_active=request.data.get("is_active", True),
        )
        record("category.created", actor=request.user, target=category, request=request)
        return Response(CategorySerializer(category).data, status=status.HTTP_201_CREATED)


class CategoryManageDetailView(APIView):
    permission_classes = [IsAdministrator]

    def patch(self, request, pk):
        category = get_object_or_404(Category, pk=pk)
        for field in ("name", "icon", "order", "is_active"):
            if field in request.data:
                setattr(category, field, request.data[field])
        category.save()
        record("category.updated", actor=request.user, target=category, request=request)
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
        record("category.deleted", actor=request.user, target=None, request=request, pk=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
