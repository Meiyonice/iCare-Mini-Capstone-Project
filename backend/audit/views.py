from django.db.models import Q, TextField
from django.db.models.functions import Cast
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.models import AuditCategory, AuditLog
from audit.serializers import AuditLogSerializer
from config.query import parse_date_param
from reports.permissions import IsAdministrator


class AuditLogListView(APIView):
    """The immutable trail. Reading it is an administrator capability.

    There is no coordinator slice any more: oversight is either an office's own
    dashboard or this whole-trail view, and the trail carries account and
    security events that belong with the administrator.
    """

    permission_classes = [IsAdministrator]
    default_category = None

    def get(self, request):
        queryset = AuditLog.objects.select_related("actor").order_by("-created_at", "-id")

        category = request.query_params.get("category") or self.default_category
        if category in AuditCategory.values:
            queryset = queryset.filter(category=category)

        if request.query_params.get("action"):
            queryset = queryset.filter(action__startswith=request.query_params["action"])
        date_from = parse_date_param(request.query_params, "date_from")
        date_to = parse_date_param(request.query_params, "date_to")
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)
        if request.query_params.get("search"):
            term = request.query_params["search"].strip()
            # Details are stored as JSON, so compare them through their text
            # form. The same cast keeps IP search working on SQLite and on
            # PostgreSQL, where inet has no text lookups.
            queryset = queryset.annotate(
                search_details=Cast("metadata", output_field=TextField()),
                search_ip=Cast("ip_address", output_field=TextField()),
            )
            queryset = queryset.filter(
                Q(action__icontains=term)
                | Q(actor_name__icontains=term)
                | Q(actor__username__icontains=term)
                | Q(actor__full_name__icontains=term)
                | Q(target_type__icontains=term)
                | Q(target_id__icontains=term)
                | Q(search_details__icontains=term)
                # The rendered details replace underscores with spaces, so a
                # term typed the way it is shown still matches the stored key.
                | Q(search_details__icontains=term.replace(" ", "_"))
                | Q(search_ip__icontains=term)
            )

        paginator = PageNumberPagination()
        paginator.page_size = 50
        page = paginator.paginate_queryset(queryset, request)
        serializer = AuditLogSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)


class SecurityLogListView(AuditLogListView):
    """The security subset of the same immutable trail."""

    default_category = AuditCategory.SECURITY
