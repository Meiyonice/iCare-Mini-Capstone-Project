import os
import platform
import shutil
import sys
import time
from datetime import timedelta

import django
from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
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
    RolePermission,
    STAFF_ROLES,
    SystemSettings,
    User,
)
from accounts.serializers import OFFICIAL_PROFILE_FIELDS, ProfileChangeRequestSerializer
from accounts.serializers_manage import (
    ManagedUserCreateSerializer,
    ManagedUserSerializer,
    ManagedUserUpdateSerializer,
    NotificationSerializer,
    StudentAccessSerializer,
    SystemSettingsSerializer,
)
from accounts.services import sync_student_access
from audit.models import AuditCategory, AuditLog
from audit.services import record
from reports.models import Report, ReportStatus
from reports.permissions import IsAdministrator, IsCoordinatorOrAdmin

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
            # workflow, the same as everyone else's. Role, sign-in state and
            # safeguarding rights are never self-editable.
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
            if (
                "safeguarding_approver" in request.data
                and bool(request.data["safeguarding_approver"]) != user.safeguarding_approver
            ):
                blocked.add("safeguarding_approver")
            if blocked:
                return Response(
                    {"detail": f"You cannot change your own {', '.join(sorted(blocked))}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        new_role = request.data.get("role", user.role)
        new_active = request.data.get("is_active", user.is_active)
        new_approver = request.data.get("safeguarding_approver", user.safeguarding_approver)
        if new_approver and new_role not in {Role.ADMIN, Role.COORDINATOR}:
            return Response(
                {"detail": "Only administrators and coordinators can be safeguarding approvers."},
                status=status.HTTP_400_BAD_REQUEST,
            )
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
            "safeguarding_approver": user.safeguarding_approver,
            "is_available": user.is_available,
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
                "safeguarding_approver": user.safeguarding_approver,
                "is_available": user.is_available,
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
        temp = "iCare-" + secrets.token_urlsafe(6)
        user.set_password(temp)
        user.must_change_password = True
        user.save(update_fields=["password", "must_change_password", "updated_at"])

        # A reset must end every existing session, not only gate new API calls:
        # otherwise a refresh token stolen before the reset keeps working.
        from rest_framework_simplejwt.token_blacklist.models import (
            BlacklistedToken,
            OutstandingToken,
        )

        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)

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
    """Minimal staff list used by the assignment dropdown."""

    permission_classes = [IsCoordinatorOrAdmin]

    def get(self, request):
        staff = User.objects.filter(
            role__in=STAFF_ROLES,
            is_active=True,
            deleted_at__isnull=True,
        ).order_by("full_name")
        report_id = request.query_params.get("exclude_report")
        if report_id and report_id.isdigit():
            staff = staff.exclude(reports_involved_in__pk=int(report_id))
        return Response(
            [
                {
                    "id": user.pk,
                    "username": user.username,
                    "name": user.display_name,
                    "role": user.role,
                    "role_label": user.get_role_display(),
                    "department": user.department,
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
            "coordinators": User.objects.filter(
                role=Role.COORDINATOR, deleted_at__isnull=True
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


# --- Role permissions -------------------------------------------------------
ROLE_LABELS = dict(Role.choices)
CONFIGURABLE_ROLES = [Role.PERSONNEL, Role.COORDINATOR, Role.ADMIN]


def _permission_payload():
    """The whole matrix, in the shape the admin screen renders."""
    from accounts import permissions as registry

    catalogue = registry.matrix()["categories"]
    roles = []
    matrix = {}
    for role in CONFIGURABLE_ROLES:
        effective = registry.role_codenames(role)
        stored = {
            row.codename: row.enabled
            for row in RolePermission.objects.filter(role=role)
        }
        matrix[role] = {code: code in effective for code in registry.PERMISSION_CODES}
        roles.append(
            {
                "role": role,
                "label": ROLE_LABELS.get(role, role),
                "permissions": sorted(effective),
                "overrides": stored,
            }
        )
    return {
        "categories": catalogue,
        "roles": roles,
        "matrix": matrix,
        "can_manage": registry.admin_lockout_safe(),
    }


class RolePermissionView(APIView):
    """Read and change what each staff role may do.

    The matrix is data, so the backend enforces whatever it holds. A change
    never reaches a report the changed role was excluded from: exclusions are a
    separate system and win over every entry here.
    """

    permission_classes = [IsAdministrator]

    def get(self, request):
        from accounts.permissions import has_permission

        if not has_permission(request.user, "system.manage_permissions"):
            return Response(
                {"detail": "Your account cannot manage role permissions."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(_permission_payload())

    @transaction.atomic
    def post(self, request):
        from accounts import permissions as registry
        from accounts.permissions import has_permission

        if not has_permission(request.user, "system.manage_permissions"):
            return Response(
                {"detail": "Your account cannot manage role permissions."},
                status=status.HTTP_403_FORBIDDEN,
            )

        changes = request.data.get("changes")
        if not isinstance(changes, list) or not changes:
            return Response(
                {"changes": "Send a non-empty list of permission changes."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        applied = []
        for change in changes:
            if not isinstance(change, dict):
                return Response(
                    {"changes": "Each change must be an object."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            role = change.get("role")
            codename = change.get("codename")
            enabled = change.get("enabled")

            if role not in CONFIGURABLE_ROLES:
                return Response(
                    {"role": f"'{role}' is not a configurable staff role."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if codename not in registry.PERMISSIONS:
                return Response(
                    {"codename": f"'{codename}' is not a known permission."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not isinstance(enabled, bool):
                return Response(
                    {"enabled": "Use true or false."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                previous, _row = registry.set_role_permission(
                    role, codename, enabled, actor=request.user
                )
            except Exception as exc:  # PermissionLockout and ValidationError
                detail = getattr(exc, "message_dict", None) or getattr(
                    exc, "messages", [str(exc)]
                )
                return Response(detail, status=status.HTTP_400_BAD_REQUEST)

            if previous != enabled:
                record(
                    "role.permission_changed",
                    actor=request.user,
                    request=request,
                    role=role,
                    codename=codename,
                    previous=previous,
                    new=enabled,
                )
                applied.append(
                    {
                        "role": role,
                        "codename": codename,
                        "previous": previous,
                        "new": enabled,
                    }
                )

        if not registry.admin_lockout_safe():
            # Belt and braces: the per-change guard above should already have
            # refused this, but never commit a state nobody can undo.
            transaction.set_rollback(True)
            return Response(
                {"detail": "That change would lock every administrator out."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = _permission_payload()
        payload["applied"] = applied
        return Response(payload)
