import os
import platform
import shutil
import sys
import time
from datetime import timedelta

import django
from django.conf import settings
from django.db import connection, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import (
    Notification,
    ProfileChangeRequest,
    Role,
    STAFF_ROLES,
    SystemSettings,
    User,
)
from accounts.serializers import OFFICIAL_PROFILE_FIELDS, ProfileChangeRequestSerializer
from accounts.password_policy import stamp
from accounts.serializers_manage import (
    ManagedUserCreateSerializer,
    ManagedUserSerializer,
    ManagedUserUpdateSerializer,
    NotificationSerializer,
    StudentAccessSerializer,
    SystemSettingsSerializer,
)
from accounts.services import revoke_sessions, sync_student_access
from audit.models import AuditCategory, AuditLog
from audit.services import record
from reports.models import CLOSED_REPORT_STATUSES, Report, ReportStatus
from reports.permissions import IsAdministrator, IsStaffMember

# Rough process start; Django has no built-in boot timestamp. Labelled as an
# estimate in the API response rather than presented as a precise figure.
PROCESS_STARTED_AT = time.time()


def paginate(request, queryset, serializer_class):
    paginator = PageNumberPagination()
    page = paginator.paginate_queryset(queryset, request)
    serializer = serializer_class(page, many=True, context={"request": request})
    return paginator.get_paginated_response(serializer.data)


def remaining_admins(exclude_pk=None):
    qs = User.objects.filter(
        role=Role.ADMIN, is_active=True, deleted_at__isnull=True
    )
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.count()


class ManagedUserListView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        queryset = User.objects.select_related("student_record").order_by("full_name")
        role_filter = request.query_params.get("role")
        if role_filter:
            roles = [value.strip() for value in role_filter.split(",") if value.strip()]
            queryset = queryset.filter(role__in=roles)
        elif request.query_params.get("scope") == "staff":
            queryset = queryset.filter(role__in=STAFF_ROLES)
        if request.query_params.get("is_active") in {"true", "false"}:
            queryset = queryset.filter(
                is_active=request.query_params["is_active"] == "true"
            )
        if request.query_params.get("include_deleted") not in {"1", "true"}:
            queryset = queryset.filter(deleted_at__isnull=True)
        else:
            queryset = queryset.filter(deleted_at__isnull=False)
        if request.query_params.get("search"):
            term = request.query_params["search"].strip()
            queryset = queryset.filter(
                Q(username__icontains=term)
                | Q(full_name__icontains=term)
                | Q(department__icontains=term)
                | Q(contact_email__icontains=term)
                | Q(contact_number__icontains=term)
            )
        return paginate(request, queryset, ManagedUserSerializer)

    def post(self, request):
        serializer = ManagedUserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        record("user.created", actor=request.user, target=user, request=request,
               role=user.role)
        return Response(
            ManagedUserSerializer(user, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ManagedUserDetailView(APIView):
    permission_classes = [IsAdministrator]

    def get_object(self, pk):
        return get_object_or_404(User, pk=pk)

    def get(self, request, pk):
        return Response(
            ManagedUserSerializer(self.get_object(pk), context={"request": request}).data
        )

    def patch(self, request, pk):
        user = self.get_object(pk)
        if user.pk == request.user.pk:
            # Official details on your own account go through the change-request
            # workflow, the same as everyone else's. Role and sign-in state are
            # never self-editable.
            self_edit_official = {
                field
                for field in OFFICIAL_PROFILE_FIELDS
                if field in request.data
                and (request.data.get(field) or "") != (getattr(user, field) or "")
            }
            if self_edit_official:
                return Response(
                    {
                        "detail": (
                            "Full name, department and position on your own account "
                            "must be approved by another administrator. Submit a "
                            "change request from your Account page."
                        ),
                        "fields": sorted(self_edit_official),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # The edit form sends every field, so compare values instead of keys.
            blocked = set()
            if "role" in request.data and request.data["role"] != user.role:
                blocked.add("role")
            if "is_active" in request.data and bool(request.data["is_active"]) != user.is_active:
                blocked.add("is_active")
            if blocked:
                return Response(
                    {"detail": f"You cannot change your own {', '.join(sorted(blocked))}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        new_role = request.data.get("role", user.role)
        new_active = request.data.get("is_active", user.is_active)
        losing_admin = user.role == Role.ADMIN and (
            new_role != Role.ADMIN or not new_active
        )
        if losing_admin and remaining_admins(exclude_pk=user.pk) == 0:
            return Response(
                {"detail": "There must always be at least one active administrator."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        before = {
            "role": user.role,
            "is_active": user.is_active,
            "department": user.department,
            "position": user.position,
            "full_name": user.full_name,
        }
        serializer = ManagedUserUpdateSerializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record(
            "user.updated", actor=request.user, target=user, request=request,
            fields=sorted(request.data.keys()), before=before,
            after={
                "role": user.role,
                "is_active": user.is_active,
                "department": user.department,
                "position": user.position,
                "full_name": user.full_name,
            },
        )
        return Response(ManagedUserSerializer(user, context={"request": request}).data)

    def delete(self, request, pk):
        user = self.get_object(pk)
        if user.pk == request.user.pk:
            return Response(
                {"detail": "You cannot delete your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if user.deleted_at is not None:
            return Response(
                {"detail": "That account is already deleted."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if user.role == Role.ADMIN and remaining_admins(exclude_pk=user.pk) == 0:
            return Response(
                {"detail": "There must always be at least one active administrator."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reason = (request.data.get("reason") or "").strip()[:255]
        user.deleted_at = timezone.now()
        user.deleted_by = request.user
        user.deletion_reason = reason
        user.is_active = False
        user.is_staff = False
        user.is_superuser = False
        user.save(
            update_fields=[
                "deleted_at", "deleted_by", "deletion_reason", "is_active",
                "is_staff", "is_superuser", "updated_at",
            ]
        )
        record("user.deleted", actor=request.user, target=user, request=request,
               reason=reason)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ManagedUserRestoreView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        if user.deleted_at is None:
            return Response(
                {"detail": "That account is not deleted."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.deleted_at = None
        user.deleted_by = None
        user.deletion_reason = ""
        user.is_active = True
        if user.role == Role.ADMIN:
            user.is_staff = True
        user.save(
            update_fields=[
                "deleted_at", "deleted_by", "deletion_reason", "is_active",
                "is_staff", "updated_at",
            ]
        )
        record("user.restored", actor=request.user, target=user, request=request)
        return Response(ManagedUserSerializer(user, context={"request": request}).data)


class ManagedUserResetPasswordView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        import secrets

        user = get_object_or_404(User, pk=pk)
        # Long enough and mixed enough to satisfy the published policy, so the
        # person is not asked to invent a temporary password themselves.
        temp = "iCare-" + secrets.token_urlsafe(9) + "#9"
        user.set_password(temp)
        user.must_change_password = True
        stamp(user)
        user.save(
            update_fields=[
                "password", "must_change_password", "password_policy_version", "updated_at",
            ]
        )

        # A reset must end every existing session, not only gate new API calls:
        # otherwise a refresh token stolen before the reset keeps working.
        revoke_sessions(user)

        record("user.password_reset", actor=request.user, target=user, request=request)
        return Response(
            {
                "detail": "Temporary password set. The account must change it at next sign-in.",
                "temporary_password": temp,
            }
        )


class ProfileChangeRequestListView(APIView):
    """Administrator review queue for official-information changes."""

    permission_classes = [IsAdministrator]

    def get(self, request):
        queryset = ProfileChangeRequest.objects.select_related("user", "decided_by")
        status_filter = request.query_params.get("status", "pending")
        if status_filter in ProfileChangeRequest.Status.values:
            queryset = queryset.filter(status=status_filter)
        elif status_filter != "all":
            queryset = queryset.filter(status=ProfileChangeRequest.Status.PENDING)
        field = request.query_params.get("field")
        if field in ProfileChangeRequest.Field.values:
            queryset = queryset.filter(field=field)
        if request.query_params.get("search"):
            term = request.query_params["search"].strip()
            queryset = queryset.filter(
                Q(user__full_name__icontains=term) | Q(user__username__icontains=term)
            )
        return paginate(request, queryset, ProfileChangeRequestSerializer)


class ProfileChangeRequestDecisionView(APIView):
    """Approve or reject one request. Nobody may decide their own."""

    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        change = get_object_or_404(
            ProfileChangeRequest.objects.select_related("user"), pk=pk
        )
        if change.user_id == request.user.pk:
            return Response(
                {"detail": "You cannot review your own change request."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if change.status != ProfileChangeRequest.Status.PENDING:
            return Response(
                {"detail": "That request has already been decided."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        decision = (request.data.get("decision") or "").strip().lower()
        if decision not in {"approve", "reject"}:
            return Response(
                {"detail": "Choose approve or reject."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reason = (request.data.get("reason") or "").strip()[:500]
        approved = decision == "approve"

        with transaction.atomic():
            change.status = (
                ProfileChangeRequest.Status.APPROVED
                if approved
                else ProfileChangeRequest.Status.REJECTED
            )
            change.decided_at = timezone.now()
            change.decided_by = request.user
            change.decision_reason = reason
            change.save(
                update_fields=["status", "decided_at", "decided_by", "decision_reason"]
            )
            if approved:
                setattr(change.user, change.field, change.requested_value)
                change.user.save(update_fields=[change.field, "updated_at"])

            label = change.field_label.lower()
            if approved:
                title = f"Your {label} change was approved"
                body = f"Your {label} is now {change.requested_value}."
            else:
                title = f"Your {label} change was not approved"
                body = f"Your {label} stays as it was."
            if reason:
                body += f" Reviewer's note: {reason}"
            Notification.objects.create(
                user=change.user,
                kind=Notification.Kind.SYSTEM,
                title=title,
                body=body,
            )

        record(
            f"account.change_request_{'approved' if approved else 'rejected'}",
            actor=request.user,
            target=change.user,
            request=request,
            field=change.field,
            requested_value=change.requested_value,
            decision_reason=reason,
        )
        return Response(ProfileChangeRequestSerializer(change).data)


class StudentAccessListView(APIView):
    """Access monitor: every student account, its enrollment and expiry."""

    permission_classes = [IsAdministrator]

    def get(self, request):
        queryset = (
            User.objects.filter(
                role=Role.STUDENT, student_record__isnull=False, deleted_at__isnull=True
            )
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

        # Filter in SQL so the database does the work. `access_state` is a
        # property, so these conditions mirror accounts.models.User.access_state.
        access_filter = request.query_params.get("access")
        now = timezone.now()
        open_access = Q(access_disabled_at__isnull=True)
        if access_filter == "active":
            queryset = queryset.filter(
                open_access, access_expires_at__isnull=True, is_active=True
            )
        elif access_filter == "grace":
            queryset = queryset.filter(
                open_access, access_expires_at__gt=now, is_active=True
            )
        elif access_filter == "expired":
            queryset = queryset.filter(Q(access_expires_at__lte=now) | Q(access_disabled_at__isnull=False))
        elif access_filter == "disabled":
            queryset = queryset.filter(is_active=False)

        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request)
        # Refresh the computed expiry for the visible page only; a GET still
        # never writes. The daily command persists changes for everyone.
        for student in page:
            sync_student_access(student, save=False)
        serializer = StudentAccessSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class PersonnelListView(APIView):
    """Minimal personnel list used by the report filters."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        staff = User.objects.filter(
            role__in=STAFF_ROLES,
            is_active=True,
            deleted_at__isnull=True,
        ).order_by("full_name")
        if request.query_params.get("department"):
            staff = staff.filter(department=request.query_params["department"])
        return Response(
            [
                {
                    "id": user.pk,
                    "username": user.username,
                    "name": user.display_name,
                    "role": user.role,
                    "role_label": user.get_role_display(),
                    "department": user.department,
                    "department_name": user.department_label,
                    "position": user.position,
                    "avatar_url": (
                        request.build_absolute_uri(user.avatar.url)
                        if user.avatar
                        else None
                    ),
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


class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            {"unread": request.user.notifications.filter(read_at__isnull=True).count()}
        )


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


def _dir_size(path):
    total = files = 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            try:
                info = os.stat(os.path.join(root, name))
            except OSError:
                continue
            total += info.st_size
            files += 1
    return total, files


class SystemMetricsView(APIView):
    """
    Real, locally measurable technical metrics.

    Nothing here is fabricated: missing values are returned as null and the
    response states how each figure was obtained. Report analytics stay on
    /api/reports/stats/ so the two are never confused.
    """

    permission_classes = [IsAdministrator]

    def get(self, request):
        started = time.perf_counter()
        db_status = "ok"
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:
            db_status = "error"
        latency_ms = round((time.perf_counter() - started) * 1000, 1)

        db_size = None
        if connection.vendor == "sqlite":
            db_path = connection.settings_dict.get("NAME")
            try:
                db_size = os.path.getsize(db_path)
            except OSError:
                db_size = None

        media_size, media_files = _dir_size(settings.MEDIA_ROOT)
        try:
            disk = shutil.disk_usage(settings.MEDIA_ROOT)
            disk_total, disk_free = disk.total, disk.free
        except OSError:
            disk_total = disk_free = None

        since = timezone.now() - timedelta(hours=24)
        recent_audit = AuditLog.objects.filter(created_at__gte=since)
        recent_security = recent_audit.filter(category=AuditCategory.SECURITY)
        recent_reports = Report.objects.filter(created_at__gte=since).count()

        counts = {
            "users_total": User.objects.count(),
            "users_active": User.objects.filter(
                is_active=True, deleted_at__isnull=True
            ).count(),
            "users_deleted": User.objects.filter(deleted_at__isnull=False).count(),
            "students": User.objects.filter(
                role=Role.STUDENT, deleted_at__isnull=True
            ).count(),
            "personnel": User.objects.filter(
                role=Role.PERSONNEL, deleted_at__isnull=True
            ).count(),
            "administrators": User.objects.filter(
                role=Role.ADMIN, deleted_at__isnull=True
            ).count(),
            "reports_total": Report.objects.count(),
            "reports_open": Report.objects.exclude(
                status__in=[ReportStatus.RESOLVED, ReportStatus.CLOSED]
            ).count(),
            "notifications_unread": Notification.objects.filter(
                read_at__isnull=True
            ).count(),
            "audit_entries": AuditLog.objects.count(),
        }

        return Response(
            {
                "generated_at": timezone.now(),
                "runtime": {
                    "python": platform.python_version(),
                    "django": django.get_version(),
                    "database_engine": connection.vendor,
                    "debug": settings.DEBUG,
                    "time_zone": settings.TIME_ZONE,
                    "server": platform.system(),
                    "process_uptime_seconds": round(time.time() - PROCESS_STARTED_AT, 0),
                    "process_uptime_note": "Approximate: measured from API process start.",
                },
                "database": {
                    "status": db_status,
                    "latency_ms": latency_ms,
                    "size_bytes": db_size,
                    "size_note": "Exact for SQLite; null when the database is remote.",
                },
                "storage": {
                    "media_size_bytes": media_size,
                    "media_files": media_files,
                    "disk_total_bytes": disk_total,
                    "disk_free_bytes": disk_free,
                    "media_root": str(settings.MEDIA_ROOT),
                },
                "counts": counts,
                "activity_24h": {
                    "reports_created": recent_reports,
                    "audit_events": recent_audit.count(),
                    "security_events": recent_security.count(),
                    "failed_logins": recent_security.filter(
                        action="auth.login_failed"
                    ).count(),
                },
                "notes": [
                    "Values are measured from this API process and its local files.",
                    "No CPU or RAM figures are shown because no monitoring agent is installed.",
                ],
            }
        )


class DepartmentDirectoryView(APIView):
    """The school's offices, with the personnel count of each.

    Departments are defined in code (accounts.departments); this endpoint only
    reports them, so a filter or an account form never hard-codes the list.
    """

    permission_classes = [IsStaffMember]

    def get(self, request):
        from accounts.departments import payload
        from reports.catalog import CATEGORY_CATALOG

        staff = (
            User.objects.filter(
                role__in=STAFF_ROLES, is_active=True, deleted_at__isnull=True
            )
            .values("department")
            .annotate(count=Count("id"))
        )
        counts = {row["department"]: row["count"] for row in staff}

        people = {}
        for person in User.objects.filter(
            role__in=STAFF_ROLES, is_active=True, deleted_at__isnull=True
        ).order_by("full_name", "username"):
            people.setdefault(person.department, []).append(
                {
                    "id": person.pk,
                    "full_name": person.full_name or person.username,
                    "username": person.username,
                    "role": person.role,
                }
            )

        owned = {
            row["owning_department"]: row["count"]
            for row in Report.objects.values("owning_department").annotate(
                count=Count("id")
            )
        }
        open_owned = {
            row["owning_department"]: row["count"]
            for row in Report.objects.exclude(status__in=CLOSED_REPORT_STATUSES)
            .values("owning_department")
            .annotate(count=Count("id"))
        }

        tags = {}
        for slug, name, _icon, _order, offices in CATEGORY_CATALOG:
            for code in offices:
                tags.setdefault(code, []).append({"slug": slug, "name": name})

        return Response(
            [
                {
                    **item,
                    "personnel_count": counts.get(item["code"], 0),
                    "personnel": people.get(item["code"], []),
                    "owned_reports": owned.get(item["code"], 0),
                    "coordinating_reports": Report.objects.filter(
                        involvements__department=item["code"],
                        involvements__status="active",
                    ).exclude(owning_department=item["code"]).distinct().count(),
                    "open_reports": open_owned.get(item["code"], 0),
                    "tags": tags.get(item["code"], []),
                }
                for item in payload()
            ]
        )
