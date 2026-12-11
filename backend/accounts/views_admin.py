"""Administrator-only endpoints: people, access, settings and system health."""

from django.db import transaction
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
    PushDevice,
    Role,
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
from accounts import system_metrics
from accounts.invitations import invite, revoke_open_invitations
from accounts.services import sync_student_access
from audit.services import record
from reports.models import CLOSED_REPORT_STATUSES, Report, ReportStatus
from reports.permissions import IsAdministrator, IsStaffMember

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
        """Create the account inactive, then email the invitation.

        No password crosses this endpoint: the account holder sets their own
        through the link. If delivery fails the account is kept, and the
        administrator can resend from the staff list.
        """
        serializer = ManagedUserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        record("user.created", actor=request.user, target=user, request=request,
               role=user.role)
        sent = invite(user, actor=request.user, request=request)
        data = ManagedUserSerializer(user, context={"request": request}).data
        data["invitation_sent"] = sent
        if not sent:
            return Response(
                {
                    **data,
                    "detail": (
                        "The account was created but the invitation email could not "
                        "be delivered. Check the mail settings, then resend the "
                        "invitation from the staff list."
                    ),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            {
                **data,
                "detail": (
                    f"Invitation sent to {user.contact_email}. "
                    f"{user.full_name or user.username} can set a password from the link."
                ),
            },
            status=status.HTTP_201_CREATED,
        )


class ManagedUserInvitationView(APIView):
    """Resend or cancel the invitation for a pending staff account."""

    permission_classes = [IsAdministrator]

    def get_object(self, pk):
        return get_object_or_404(User, pk=pk)

    def post(self, request, pk):
        user = self.get_object(pk)
        blocked = self._blocked(user)
        if blocked:
            return Response(blocked, status=status.HTTP_400_BAD_REQUEST)
        sent = invite(
            user, actor=request.user, request=request, action="user.invitation_resent"
        )
        data = ManagedUserSerializer(user, context={"request": request}).data
        if not sent:
            return Response(
                {
                    **data,
                    "detail": (
                        "The invitation email could not be delivered. Check the mail "
                        "settings, then try again."
                    ),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            {
                **data,
                "invitation_sent": True,
                "detail": (
                    f"A new invitation was sent to {user.contact_email}. The previous "
                    "link no longer works."
                ),
            }
        )

    def delete(self, request, pk):
        user = self.get_object(pk)
        blocked = self._blocked(user)
        if blocked:
            return Response(blocked, status=status.HTTP_400_BAD_REQUEST)
        cancelled = revoke_open_invitations(user)
        if not cancelled:
            return Response(
                {"detail": "There is no open invitation to cancel."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        record("user.invitation_revoked", actor=request.user, target=user, request=request)
        data = ManagedUserSerializer(user, context={"request": request}).data
        return Response(
            {
                **data,
                "detail": "The invitation was cancelled. The link no longer works.",
            }
        )

    @staticmethod
    def _blocked(user):
        if user.deleted_at is not None:
            return {"detail": "That account is deleted."}
        if user.role == Role.STUDENT:
            return {"detail": "Student accounts do not use staff invitations."}
        if user.is_active:
            return {
                "detail": (
                    "That account is already active and signs in with its own "
                    "password."
                )
            }
        if not user.contact_email:
            return {
                "detail": "Add an email address to the account before sending an invitation."
            }
        return None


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


class PushDeviceView(APIView):
    """Bind or release this phone for push alerts.

    The token is the Expo push token of the installation. Registering it for
    another account (a shared classroom phone) moves it to that account, so the
    previous student stops receiving alerts on this device.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = str(request.data.get("token") or "").strip()
        if not token or len(token) > 200:
            return Response(
                {"detail": "A push token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        platform = str(request.data.get("platform") or "").strip().lower()
        if platform not in PushDevice.Platform.values:
            platform = PushDevice.Platform.ANDROID
        PushDevice.objects.update_or_create(
            token=token,
            defaults={"user": request.user, "platform": platform},
        )
        # A person may sign in on more than one phone; old rows are pruned so a
        # phone that was never seen again does not collect alerts forever.
        stale = list(
            PushDevice.objects.filter(user=request.user)
            .exclude(token=token)
            .order_by("-updated_at")
            .values_list("id", flat=True)[3:]
        )
        if stale:
            PushDevice.objects.filter(id__in=stale).delete()
        return Response({"detail": "This phone will receive iCare alerts."})

    def delete(self, request):
        token = str(request.data.get("token") or "").strip()
        queryset = PushDevice.objects.filter(user=request.user)
        if token:
            queryset = queryset.filter(token=token)
        queryset.delete()
        return Response({"detail": "This phone will no longer receive iCare alerts."})


class SystemMetricsView(APIView):
    """Health, activity, storage, security and backup for an administrator.

    Every figure comes from accounts.system_metrics, which measures the real
    process, database, evidence storage and configured mail sender. Report
    analytics stay on /api/reports/stats/ so the two are never confused.
    """

    permission_classes = [IsAdministrator]

    def get(self, request):
        return Response(system_metrics.collect())


class DepartmentDirectoryView(APIView):
    """The school's offices, with personnel, load and routed tags of each.

    Departments are defined in code (accounts.departments); this endpoint only
    reports them, so a filter or an account form never hard-codes the list. The
    tags are the stored routing, which an administrator may change.
    """

    permission_classes = [IsStaffMember]

    def get(self, request):
        from accounts.departments import payload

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

        # The offices stored per tag, not the catalogue in code: an
        # administrator can change this from the Departments page.
        from reports.models import Category

        tags = {}
        for category in Category.objects.filter(is_active=True).prefetch_related(
            "routing"
        ):
            for code in category.departments:
                tags.setdefault(code, []).append(
                    {"slug": category.slug, "name": category.name}
                )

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
