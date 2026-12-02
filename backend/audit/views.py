from django.db.models import Q
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from audit.models import AuditCategory, AuditLog
from audit.serializers import AuditLogSerializer
from reports.permissions import IsAdministrator


class CanReadAuditLog(BasePermission):
    """
    Administrators read the whole trail; coordinators read the operational
    report trail only (see AuditLogListView). Everyone else is refused.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in {
            Role.ADMIN,
            Role.COORDINATOR,
        }


class AuditLogListView(APIView):
    permission_classes = [CanReadAuditLog]
    default_category = None

    def get(self, request):
        queryset = AuditLog.objects.select_related("actor").order_by("-created_at", "-id")

        # Coordinator oversight is limited to report workflow events. Account,
        # security, system configuration and identity-disclosure entries are
        # never queried for them, whatever the request asks for — the filter is
        # applied server-side, not by hiding a control in the browser.
        coordinator_view = request.user.role == Role.COORDINATOR
        if coordinator_view:
            queryset = queryset.filter(category=AuditCategory.REPORT)
        else:
            category = request.query_params.get("category") or self.default_category
            if category in AuditCategory.values:
                queryset = queryset.filter(category=category)

        if request.query_params.get("action"):
            queryset = queryset.filter(action__startswith=request.query_params["action"])
        if request.query_params.get("date_from"):
            queryset = queryset.filter(created_at__date__gte=request.query_params["date_from"])
        if request.query_params.get("date_to"):
            queryset = queryset.filter(created_at__date__lte=request.query_params["date_to"])
        if request.query_params.get("search"):
            term = request.query_params["search"].strip()
            conditions = (
                Q(action__icontains=term)
                | Q(actor_name__icontains=term)
                | Q(actor__username__icontains=term)
                | Q(target_id__icontains=term)
            )
            if not coordinator_view:
                # Searching by a person's name is an administrator capability.
                conditions |= Q(actor__full_name__icontains=term)
            queryset = queryset.filter(conditions)

        paginator = PageNumberPagination()
        paginator.page_size = 50
        page = paginator.paginate_queryset(queryset, request)
        serializer = AuditLogSerializer(
            page, many=True, context={"request": request, "viewer": request.user}
        )
        return paginator.get_paginated_response(serializer.data)


class SecurityLogListView(AuditLogListView):
    """The security subset of the same immutable trail — administrators only."""

    permission_classes = [IsAdministrator]
    default_category = AuditCategory.SECURITY
