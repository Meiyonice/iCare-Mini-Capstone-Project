from django.db.models import Q
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.models import AuditLog
from audit.serializers import AuditLogSerializer
from reports.permissions import IsAdministrator


class AuditLogListView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        queryset = AuditLog.objects.select_related("actor")
        if request.query_params.get("action"):
            queryset = queryset.filter(action__startswith=request.query_params["action"])
        if request.query_params.get("search"):
            term = request.query_params["search"].strip()
            queryset = queryset.filter(
                Q(action__icontains=term)
                | Q(actor__full_name__icontains=term)
                | Q(actor__username__icontains=term)
                | Q(target_id__icontains=term)
            )

        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = AuditLogSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)
