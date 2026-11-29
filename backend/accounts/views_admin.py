from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Notification, Role, SystemSettings, User
from accounts.serializers_manage import (
    ManagedUserCreateSerializer,
    ManagedUserSerializer,
    ManagedUserUpdateSerializer,
    NotificationSerializer,
    StudentAccessSerializer,
    SystemSettingsSerializer,
)
from accounts.services import sync_student_access
from audit.services import record
from reports.permissions import IsAdministrator


def paginate(request, queryset, serializer_class):
    paginator = PageNumberPagination()
    page = paginator.paginate_queryset(queryset, request)
    serializer = serializer_class(page, many=True, context={"request": request})
    return paginator.get_paginated_response(serializer.data)


class ManagedUserListView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        queryset = User.objects.select_related("student_record").order_by("full_name")
        if request.query_params.get("role"):
            queryset = queryset.filter(role=request.query_params["role"])
        if request.query_params.get("is_active") in {"true", "false"}:
            queryset = queryset.filter(
                is_active=request.query_params["is_active"] == "true"
            )
        if request.query_params.get("search"):
            term = request.query_params["search"].strip()
            queryset = queryset.filter(
                Q(username__icontains=term)
                | Q(full_name__icontains=term)
                | Q(email__icontains=term)
            )
        return paginate(request, queryset, ManagedUserSerializer)

    def post(self, request):
        serializer = ManagedUserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        record("user.created", actor=request.user, target=user, request=request,
               role=user.role)
        return Response(
            ManagedUserSerializer(user).data, status=status.HTTP_201_CREATED
        )


class ManagedUserDetailView(APIView):
    permission_classes = [IsAdministrator]

    def get_object(self, pk):
        return get_object_or_404(User, pk=pk)

    def get(self, request, pk):
        return Response(ManagedUserSerializer(self.get_object(pk)).data)

    def patch(self, request, pk):
        user = self.get_object(pk)
        if user.pk == request.user.pk:
            blocked = {"role", "is_active"} & set(request.data)
            if blocked:
                return Response(
                    {"detail": f"You cannot change your own {', '.join(sorted(blocked))}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        serializer = ManagedUserUpdateSerializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record("user.updated", actor=request.user, target=user, request=request,
               fields=sorted(request.data.keys()))
        return Response(ManagedUserSerializer(user).data)


class StudentAccessListView(APIView):
    """Access monitor: every student account, its enrollment and expiry."""

    permission_classes = [IsAdministrator]

    def get(self, request):
        queryset = (
            User.objects.filter(role=Role.STUDENT, student_record__isnull=False)
            .select_related("student_record")
            .order_by("full_name")
        )
        if request.query_params.get("search"):
            term = request.query_params["search"].strip()
            queryset = queryset.filter(
                Q(full_name__icontains=term)
                | Q(username__icontains=term)
                | Q(student_record__student_id__icontains=term)
            )

        # Keep the stored expiry in step with the SIS before reporting it.
        students = list(queryset)
        for student in students:
            sync_student_access(student)

        access_filter = request.query_params.get("access")
        if access_filter in {"active", "grace", "expired", "disabled"}:
            students = [s for s in students if s.access_state == access_filter]

        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(students, request) if isinstance(students, list) else students
        serializer = StudentAccessSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class PersonnelListView(APIView):
    """Minimal staff list used by the assignment dropdown."""

    permission_classes = [IsAdministrator]

    def get(self, request):
        staff = User.objects.filter(
            role__in=[Role.PERSONNEL, Role.ADMIN], is_active=True
        ).order_by("full_name")
        return Response(
            [
                {
                    "id": user.pk,
                    "name": user.display_name,
                    "role": user.role,
                    "role_label": user.get_role_display(),
                    "department": user.department,
                }
                for user in staff
            ]
        )


class SystemSettingsView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        return Response(SystemSettingsSerializer(SystemSettings.load()).data)

    def patch(self, request):
        settings_obj = SystemSettings.load()
        serializer = SystemSettingsSerializer(
            settings_obj, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record("settings.updated", actor=request.user, request=request,
               fields=sorted(request.data.keys()))
        return Response(serializer.data)


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = request.user.notifications.select_related("report")
        if request.query_params.get("unread") in {"1", "true"}:
            queryset = queryset.filter(read_at__isnull=True)
        return paginate(request, queryset, NotificationSerializer)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, user=request.user)
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response({"detail": "Marked as read."})


class NotificationReadAllView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        updated = request.user.notifications.filter(read_at__isnull=True).update(
            read_at=timezone.now()
        )
        return Response({"updated": updated})
