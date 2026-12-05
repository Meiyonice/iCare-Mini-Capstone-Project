"""
Report API.

Student surface            Staff surface
/api/reports/              /api/reports/staff/
/api/reports/<id>/         /api/reports/staff/<id>/
/api/reports/<id>/messages/    /api/reports/staff/<id>/status/
/api/reports/track/<code>/     /api/reports/staff/<id>/assign/
/api/reports/lookup/           /api/reports/staff/<id>/messages/
/api/reports/attachments/<id>/ /api/reports/staff/<id>/history/
"""

from pathlib import Path

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q, Subquery
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status as http_status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Notification, Role, STAFF_ROLES, User
from audit.services import record
from reports.models import (
    CLOSED_REPORT_STATUSES,
    AssignmentStatus,
    Category,
    Priority,
    Report,
    ReportAssignment,
    ReportAttachment,
    ReportMessage,
    ReportPriorityChange,
    ReportStatus,
    ReportTransfer,
    ReportType,
    SenderRole,
    TransferStatus,
    generate_secret_code,
)
from reports.notifications import (
    notify,
    notify_admins,
    notify_claimants,
    notify_coordinators,
    notify_oversight,
)
from reports.permissions import (
    IsCoordinatorOrAdmin,
    IsStaffMember,
    IsStudent,
    can_claim_report,
    can_manage_report,
    can_view_report,
    has_conflict,
    is_excluded,
    require_permission,
    scoped_reports,
)
from reports import services
from reports.recommendations import (
    recommend_assignees,
    recommend_reports_for,
    transfer_suggestions,
)
from reports.serializers import (
    AssignSerializer,
    AttachmentSerializer,
    CategorySerializer,
    InvolvedStaffUpdateSerializer,
    MessageCreateSerializer,
    PriorityUpdateSerializer,
    ReleaseSerializer,
    ReportCreateSerializer,
    ReportTransferSerializer,
    StaffConversationSerializer,
    StaffMessageSerializer,
    StaffReportDetailSerializer,
    StaffReportListSerializer,
    StatusUpdateSerializer,
    StudentMessageSerializer,
    StudentReportSerializer,
    TransferCreateSerializer,
    TransferDecisionSerializer,
    create_status_entry,
    kind_for_filename,
)
from reports.throttles import ReportLookupThrottle
from reports.validators import sanitise_attachments, validate_attachments


PRIORITY_RANK = {
    Priority.LOW: 0,
    Priority.NORMAL: 1,
    Priority.HIGH: 2,
    Priority.CRITICAL: 3,
}


def paginated(request, queryset, serializer_class):
    paginator = PageNumberPagination()
    page = paginator.paginate_queryset(queryset, request)
    serializer = serializer_class(page, many=True, context={"request": request})
    return paginator.get_paginated_response(serializer.data)


def filtered_reports(queryset, request):
    params = request.query_params
    if params.get("status"):
        wanted = [s.strip() for s in params["status"].split(",") if s.strip()]
        queryset = queryset.filter(status__in=wanted)
    if params.get("report_type"):
        queryset = queryset.filter(report_type=params["report_type"])
    if params.get("priority"):
        wanted = [p.strip() for p in params["priority"].split(",") if p.strip()]
        queryset = queryset.filter(priority__in=wanted)
    if params.get("category"):
        value = params["category"]
        if value.isdigit():
            queryset = queryset.filter(category_id=int(value))
        else:
            queryset = queryset.filter(category__slug=value)
    assignment = params.get("assigned_to") or params.get("assigned")
    if assignment:
        if assignment == "me" and request.user.is_authenticated:
            queryset = queryset.filter(assigned_to=request.user)
        elif assignment == "unassigned":
            queryset = queryset.filter(assigned_to__isnull=True)
        elif assignment.isdigit():
            queryset = queryset.filter(assigned_to_id=int(assignment))
    if params.get("department"):
        queryset = queryset.filter(assigned_to__department__iexact=params["department"])
    if params.get("position"):
        queryset = queryset.filter(assigned_to__position__iexact=params["position"])
    if params.get("date_from"):
        queryset = queryset.filter(created_at__date__gte=params["date_from"])
    if params.get("date_to"):
        queryset = queryset.filter(created_at__date__lte=params["date_to"])
    if params.get("search"):
        term = params["search"].strip()
        queryset = queryset.filter(
            Q(title__icontains=term)
            | Q(description__icontains=term)
            | Q(report_number__icontains=term)
            | Q(tracking_code__icontains=term)
        )
    ordering = params.get("ordering", "-created_at")
    allowed = {"created_at", "updated_at", "last_activity_at", "status", "report_number"}
    if ordering.lstrip("-") in allowed:
        queryset = queryset.order_by(ordering)
    return queryset


# --- shared -----------------------------------------------------------------
class CategoryListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        categories = Category.objects.filter(is_active=True)
        return Response(CategorySerializer(categories, many=True).data)


class AttachmentDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        attachment = get_object_or_404(ReportAttachment.objects.select_related("report"), pk=pk)
        if not can_view_report(request.user, attachment.report):
            # 404, not 403: do not confirm that someone else's report exists.
            raise NotFound("File not found.")

        if request.user.role != Role.STUDENT:
            record("attachment.downloaded", actor=request.user, target=attachment.report,
                   request=request, attachment_id=attachment.pk)

        if attachment.report.report_type == ReportType.ANONYMOUS:
            filename = f"evidence-{attachment.pk}{Path(attachment.file.name).suffix}"
        else:
            filename = attachment.original_name or Path(attachment.file.name).name
        return FileResponse(
            attachment.file.open("rb"), as_attachment=True, filename=filename
        )


class AnonymousLookupView(APIView):
    """
    Track a report with its reference + one-time secret, without an account.

    The secret is compared against a password hash and the endpoint is rate
    limited, so a reference alone is not enough to read someone's concern.
    """

    permission_classes = [AllowAny]
    throttle_classes = [ReportLookupThrottle]

    def post(self, request):
        reference = (request.data.get("reference") or "").strip().lstrip("#")
        secret = (request.data.get("secret_code") or "").strip().upper()
        if not reference or not secret:
            return Response(
                {"detail": "Enter the report reference and secret code."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        queryset = Report.objects.select_related("category").prefetch_related("attachments")
        report = None
        if reference.isdigit():
            report = queryset.filter(report_number=int(reference)).first()
        if report is None:
            report = queryset.filter(tracking_code__iexact=reference).first()

        # Always run a hash check (even on a miss) so timing does not reveal
        # whether the reference exists.
        candidate_hash = report.secret_hash if report and report.secret_hash else make_password("x")
        matched = check_password(secret, candidate_hash)
        if report is None or not report.secret_hash or not matched:
            record("report.lookup_failed", request=request, reference=reference[:40])
            return Response(
                {"detail": "That reference and secret code do not match a report."},
                status=http_status.HTTP_404_NOT_FOUND,
            )

        record("report.lookup", target=report, request=request)
        data = StudentReportSerializer(report, context={"request": request}).data
        data["messages"] = StudentMessageSerializer(
            report.messages.filter(is_internal=False).select_related("sender"), many=True
        ).data
        data["status_history"] = [
            {
                "to_status": entry.to_status,
                "note": entry.note,
                "created_at": entry.created_at,
            }
            for entry in report.status_history.all()[:20]
        ]
        return Response(data)


# --- student ----------------------------------------------------------------
class PersonnelDirectoryView(APIView):
    """Active personnel a student can name as involved in a report.

    Students only, active accounts only, staff roles only. Every other kind of
    account — including other students — is unreachable here by construction.
    """

    permission_classes = [IsStudent]

    def get(self, request):
        queryset = User.objects.filter(
            role__in=STAFF_ROLES, is_active=True, deleted_at__isnull=True
        )
        term = (request.query_params.get("search") or "").strip()
        if term:
            queryset = queryset.filter(
                Q(full_name__icontains=term)
                | Q(username__icontains=term)
                | Q(department__icontains=term)
                | Q(position__icontains=term)
            )
        department = (request.query_params.get("department") or "").strip()
        if department:
            queryset = queryset.filter(department__iexact=department)
        queryset = queryset.order_by("full_name", "username")[:200]
        return Response(
            [
                {
                    "id": person.pk,
                    "full_name": person.display_name,
                    "role": person.role,
                    "role_label": person.get_role_display(),
                    "department": person.department,
                    "position": person.position,
                }
                for person in queryset
            ]
        )


class StudentReportListCreateView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        queryset = (
            Report.objects.filter(submitted_by=request.user)
            .select_related("category")
            .prefetch_related("attachments")
            .annotate(
                visible_messages_count=Count(
                    "messages", filter=Q(messages__is_internal=False)
                )
            )
        )
        return paginated(request, filtered_reports(queryset, request), StudentReportSerializer)

    def post(self, request):
        serializer = ReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        files = request.FILES.getlist("attachments")
        validate_attachments(files)
        # Images are re-encoded before storage so EXIF/GPS metadata cannot
        # identify an anonymous reporter, and a file that claims to be an image
        # but does not decode is rejected rather than stored.
        safe_files = sanitise_attachments(files)

        data = serializer.validated_data
        plain_secret = generate_secret_code()
        saved_paths = []
        involved = list(data.get("involved_staff") or [])

        try:
            with transaction.atomic():
                report = Report.objects.create(
                    report_type=data["report_type"],
                    category=data["category"],
                    title=data["title"].strip(),
                    description=data["description"].strip(),
                    submitted_by=request.user,
                    secret_hash=make_password(plain_secret),
                    assignment_status=AssignmentStatus.UNASSIGNED,
                )
                # Saved in the same transaction as the report: a report and its
                # exclusion list are never allowed to disagree.
                if involved:
                    report.involved_staff.set(involved)
                for upload, sanitised in zip(files, safe_files):
                    attachment = ReportAttachment.objects.create(
                        report=report,
                        kind=kind_for_filename(upload.name),
                        file=sanitised or upload,
                        original_name=upload.name[:255],
                        mime_type=getattr(upload, "content_type", "")[:120],
                        size_bytes=(
                            sanitised.size if sanitised
                            else getattr(upload, "size", 0)
                        ),
                        uploaded_by=request.user,
                    )
                    if attachment.file:
                        saved_paths.append(attachment.file.path)

                create_status_entry(
                    report, "", ReportStatus.SUBMITTED, request.user, "Report submitted"
                )
                record("report.created", actor=request.user, target=report,
                       request=request, report_type=report.report_type)
        except Exception:
            # The transaction rolled back, so remove any evidence already written.
            for path in saved_paths:
                try:
                    Path(path).unlink(missing_ok=True)
                except OSError:
                    pass
            raise

        notify_admins(
            Notification.Kind.NEW_REPORT,
            f"New {report.get_report_type_display().lower()} report {report.report_number}",
            report.title,
            report,
        )
        notify_coordinators(
            Notification.Kind.REPORT_TRIAGE,
            f"Report {report.report_number} is awaiting triage",
            report.title,
            report,
        )
        # Tell the people who can actually claim it. Anyone the student named is
        # skipped by notify(), so an excluded person is never told it exists.
        notify_claimants(
            Notification.Kind.POOL_REPORT_AVAILABLE,
            f"New report {report.report_number} is available to claim",
            report.title,
            report,
        )
        services.mark_independent_if_needed(report, request=request)

        report._plain_secret = plain_secret
        return Response(
            StudentReportSerializer(report, context={"request": request}).data,
            status=http_status.HTTP_201_CREATED,
        )


class StudentReportDetailView(APIView):
    permission_classes = [IsStudent]

    def get(self, request, pk):
        report = get_object_or_404(
            Report.objects.select_related("category")
            .prefetch_related("attachments")
            .annotate(
                visible_messages_count=Count(
                    "messages", filter=Q(messages__is_internal=False)
                )
            ),
            pk=pk,
            submitted_by=request.user,
        )
        return Response(StudentReportSerializer(report, context={"request": request}).data)


class StudentReportTrackView(APIView):
    """Look a report up by its tracking code — still only your own reports."""

    permission_classes = [IsStudent]

    def get(self, request, code):
        report = get_object_or_404(
            Report.objects.select_related("category")
            .prefetch_related("attachments")
            .annotate(
                visible_messages_count=Count(
                    "messages", filter=Q(messages__is_internal=False)
                )
            ),
            tracking_code__iexact=code,
        )
        if report.submitted_by_id != request.user.pk:
            raise PermissionDenied("That tracking code does not belong to your account.")
        return Response(StudentReportSerializer(report, context={"request": request}).data)


class StudentMessageView(APIView):
    permission_classes = [IsStudent]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk, submitted_by=request.user)
        messages = report.messages.filter(is_internal=False).select_related("sender")
        # Reading the thread clears the student's unread marker for staff replies.
        report.messages.filter(
            is_internal=False, sender_role=SenderRole.STAFF, read_by_student_at__isnull=True
        ).update(read_by_student_at=timezone.now())
        return Response(StudentMessageSerializer(messages, many=True).data)

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk, submitted_by=request.user)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        message = ReportMessage.objects.create(
            report=report,
            sender=request.user,
            sender_role=SenderRole.STUDENT,
            sender_name_snapshot=request.user.display_name,
            body=serializer.validated_data["body"],
            is_internal=False,  # students can never write internal notes
        )
        report.touch()
        record("report.student_message", actor=request.user, target=report, request=request)

        recipients = []
        if report.assigned_to_id:
            recipients.append(report.assigned_to)
        else:
            # Nobody owns the report yet, so the unassigned queue does:
            # coordinators triage it and administrators oversee it. Both must
            # hear about a student reply, not only the administrators.
            recipients.extend(
                User.objects.filter(
                    role__in=[Role.ADMIN, Role.COORDINATOR],
                    is_active=True,
                    deleted_at__isnull=True,
                )
            )
        for recipient in recipients:
            notify(
                recipient,
                Notification.Kind.NEW_MESSAGE,
                f"New message from the student on report {report.report_number}",
                "Open the report to reply.",
                report,
            )

        return Response(
            StudentMessageSerializer(message).data, status=http_status.HTTP_201_CREATED
        )


# --- staff ------------------------------------------------------------------
class StaffReportListView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request):
        queryset = Report.objects.select_related(
            "category", "submitted_by__student_record", "assigned_to"
        ).prefetch_related("transfers")

        # Personnel see assigned work plus the unassigned queue; admins see all.
        # Both lose any report that names them as a subject.
        queryset = scoped_reports(request.user, queryset)

        return paginated(request, filtered_reports(queryset, request), StaffReportListSerializer)


class StaffCapabilitiesView(APIView):
    """What this account may do right now, resolved by the backend.

    The frontend uses it to hide actions it cannot perform; the API enforces the
    same checks on every call, so this endpoint is a convenience, never the gate.
    """

    permission_classes = [IsStaffMember]

    def get(self, request):
        from accounts.permissions import codenames_for

        permissions = codenames_for(request.user)
        pool = (
            Report.objects.filter(assigned_to__isnull=True)
            .exclude(status__in=CLOSED_REPORT_STATUSES)
            .exclude(involved_staff=request.user)
            .count()
        )
        return Response(
            {
                "role": request.user.role,
                "permissions": sorted(permissions),
                "can_claim": "reports.claim" in permissions,
                "can_view_pool": "reports.view_unassigned" in permissions,
                "can_release": "reports.release" in permissions,
                "can_transfer": "reports.request_transfer" in permissions,
                "can_reassign": "oversight.reassign" in permissions,
                "can_monitor": "oversight.monitor_assignments" in permissions,
                "pool_count": pool,
                "my_open_count": Report.objects.filter(
                    assigned_to=request.user
                ).exclude(status__in=CLOSED_REPORT_STATUSES).count(),
                "transfers_awaiting_me": ReportTransfer.objects.filter(
                    to_user=request.user, status=TransferStatus.PENDING
                ).count(),
            }
        )


class StaffPoolView(APIView):
    """The shared pool of unassigned reports, first-come first-served."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        require_permission(
            request.user,
            "reports.view_unassigned",
            "Your role cannot see the unassigned pool.",
        )
        queryset = (
            Report.objects.filter(assigned_to__isnull=True)
            .exclude(status__in=CLOSED_REPORT_STATUSES)
            .select_related("category", "assigned_to")
            .prefetch_related("transfers")
            .exclude(involved_staff=request.user)
        )
        queryset = filtered_reports(queryset, request)

        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request)
        data = StaffReportListSerializer(
            page, many=True, context={"request": request}
        ).data

        # Attach this person's own fit to each report. Never a decision: the
        # report is still claimed by whoever gets there first.
        if request.query_params.get("recommended") in {"1", "true"}:
            scores = {item["report"]: item for item in recommend_reports_for(request.user, limit=200)}
            for row in data:
                suggestion = scores.get(row["id"])
                row["recommendation"] = (
                    {"score": suggestion["score"], "reasons": suggestion["reasons"]}
                    if suggestion
                    else None
                )

        from accounts.permissions import has_permission

        response = paginator.get_paginated_response(data)
        response.data["capabilities"] = {
            "can_claim": has_permission(request.user, "reports.claim"),
            "pool_count": paginator.page.paginator.count,
        }
        return response


class StaffRecommendedReportsView(APIView):
    """Pool reports this person is best placed to handle. Suggest, never claim."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        require_permission(
            request.user,
            "reports.view_unassigned",
            "Your role cannot see the unassigned pool.",
        )
        return Response(
            {
                "recommendations": recommend_reports_for(request.user),
                "note": "Suggestions only. Claiming is still first come, first served.",
            }
        )


class StaffClaimView(APIView):
    """Claim an unassigned report. Losing a race returns 409, not a silent no-op."""

    permission_classes = [IsStaffMember]

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        report, claimed = services.claim_report(request.user, report, request=request)
        return Response(
            {
                "detail": (
                    "You are now handling this report."
                    if claimed
                    else "You already handle this report."
                ),
                "claimed": claimed,
                "report": StaffReportDetailSerializer(
                    report, context={"request": request}
                ).data,
            },
            status=http_status.HTTP_200_OK if not claimed else http_status.HTTP_201_CREATED,
        )


class StaffReleaseView(APIView):
    permission_classes = [IsStaffMember]

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        serializer = ReleaseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = services.release_report(
            request.user, report, serializer.validated_data["reason"], request=request
        )
        return Response(
            {
                "detail": "This report is back in the unassigned pool.",
                "report": StaffReportDetailSerializer(
                    report, context={"request": request}
                ).data,
            }
        )


class StaffTransferRecipientsView(APIView):
    """Eligible recipients for a transfer: active, permitted, never excluded."""

    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_view_report(request.user, report):
            raise NotFound("Report not found.")
        people = services.transfer_recipients(report, exclude_user=request.user)
        suggestions = {
            item["id"]: item for item in transfer_suggestions(report, limit=50)
        }
        return Response(
            [
                {
                    "id": person.pk,
                    "full_name": person.display_name,
                    "role": person.role,
                    "role_label": person.get_role_display(),
                    "department": person.department,
                    "position": person.position,
                    "open_cases": suggestions.get(person.pk, {}).get("open_cases"),
                    "score": suggestions.get(person.pk, {}).get("score"),
                    "reasons": suggestions.get(person.pk, {}).get("reasons", []),
                }
                for person in people
            ]
        )


class StaffTransferListCreateView(APIView):
    """Incoming and outgoing transfer requests, and creating a new request."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        direction = request.query_params.get("direction", "incoming")
        queryset = (
            ReportTransfer.objects.select_related(
                "report", "report__category", "from_user", "to_user", "requested_by"
            )
            .exclude(report__involved_staff=request.user)
        )
        if direction == "incoming":
            queryset = queryset.filter(to_user=request.user)
        elif direction == "outgoing":
            queryset = queryset.filter(from_user=request.user)
        elif direction == "all":
            # Oversight sees every pending request; everyone else sees their own.
            if not require_oversight_transfers(request):
                queryset = queryset.filter(
                    Q(to_user=request.user) | Q(from_user=request.user)
                )
        else:
            queryset = queryset.filter(to_user=request.user)

        state = request.query_params.get("status")
        if state in TransferStatus.values:
            queryset = queryset.filter(status=state)
        elif direction in {"incoming", "outgoing", "mine"}:
            queryset = queryset.filter(status=TransferStatus.PENDING)

        return Response(
            {
                "results": ReportTransferSerializer(
                    queryset[:100], many=True, context={"request": request}
                ).data
            }
        )


class StaffTransferCreateView(APIView):
    """Ask another eligible person to take the report. Ownership does not move."""

    permission_classes = [IsStaffMember]

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        serializer = TransferCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        transfer = services.request_transfer(
            request.user,
            report,
            serializer.validated_data["to_user"],
            serializer.validated_data["reason"],
            request=request,
        )
        return Response(
            {
                "detail": "Transfer request sent. You stay assigned until it is accepted.",
                "transfer": ReportTransferSerializer(
                    transfer, context={"request": request}
                ).data,
            },
            status=http_status.HTTP_201_CREATED,
        )


class StaffTransferDecisionView(APIView):
    """Accept, decline or cancel a transfer request."""

    permission_classes = [IsStaffMember]

    def post(self, request, pk, action):
        transfer = get_object_or_404(
            ReportTransfer.objects.select_related("report", "from_user", "to_user"),
            pk=pk,
        )
        serializer = TransferDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = serializer.validated_data.get("note", "")

        if action == "accept":
            # Notifications must fire after the transaction commits, so the
            # service decides the row first and this view reports the outcome.
            transfer = services.accept_transfer(
                request.user, transfer, request=request, note=note
            )
            detail = "Transfer accepted. You now handle this report."
        elif action == "decline":
            transfer = services.decline_transfer(
                request.user, transfer, request=request, note=note
            )
            detail = "Transfer declined. The current handler keeps the report."
        elif action == "cancel":
            transfer = services.cancel_transfer(
                request.user, transfer, request=request, note=note
            )
            detail = "Transfer request cancelled."
        else:
            raise NotFound("Unknown transfer action.")

        return Response(
            {
                "detail": detail,
                "transfer": ReportTransferSerializer(
                    transfer, context={"request": request}
                ).data,
            }
        )


def require_oversight_transfers(request):
    """True when the caller may see every pending transfer."""
    from accounts.permissions import has_permission

    return has_permission(request.user, "oversight.view_pending_transfers")


class StaffRequestUpdateView(APIView):
    """Oversight asks a handler for a progress update on a case."""

    permission_classes = [IsStaffMember]

    def post(self, request, pk):
        require_permission(request.user, "oversight.request_updates")
        report = get_object_or_404(Report, pk=pk)
        if is_excluded(request.user, report):
            # 404 rather than 403: do not confirm the report to someone named
            # in it, even if they are a coordinator.
            raise NotFound("Report not found.")
        if not report.assigned_to_id:
            return Response(
                {"detail": "This report has no handler to ask."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        note = (request.data.get("note") or "").strip()[:255]
        record(
            "report.update_requested",
            actor=request.user,
            target=report,
            request=request,
            to_user=report.assigned_to_id,
            note=note,
        )
        notify(
            report.assigned_to,
            Notification.Kind.STAFF_UPDATE_REQUESTED,
            f"Update requested on report {report.report_number}",
            note or "Oversight asked for a progress update.",
            report,
        )
        return Response({"detail": "Update request sent."})


class StaffAssignmentHistoryView(APIView):
    """Full assignment trail for one report."""

    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        require_permission(request.user, "reports.view_assignment_history")
        report = get_object_or_404(Report, pk=pk)
        if not can_view_report(request.user, report):
            raise NotFound("Report not found.")
        from reports.serializers import ReportAssignmentSerializer

        rows = report.assignment_history.select_related(
            "from_user", "to_user", "assigned_by", "ended_by"
        )
        return Response(ReportAssignmentSerializer(rows, many=True).data)


class StaffReportDetailView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(
            Report.objects.select_related(
                "category", "submitted_by__student_record", "assigned_to"
            ).prefetch_related(
                "attachments", "status_history__changed_by", "involved_staff",
                "assignment_history__from_user", "assignment_history__to_user",
                "priority_history", "transfers",
            ),
            pk=pk,
        )
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not available to you.")

        record("report.viewed", actor=request.user, target=report, request=request,
               report_type=report.report_type)
        return Response(StaffReportDetailSerializer(report, context={"request": request}).data)


class StaffReportStatusView(APIView):
    permission_classes = [IsStaffMember]

    # State, history and audit are one unit: a crash must not leave the report
    # changed without its history row.
    @transaction.atomic
    def post(self, request, pk):
        require_permission(
            request.user,
            "investigation.update_status",
            "Your role cannot change investigation status.",
        )
        report = get_object_or_404(Report, pk=pk)
        if not can_manage_report(request.user, report):
            raise PermissionDenied("Assign this report to yourself before changing its status.")

        serializer = StatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]
        note = serializer.validated_data.get("note", "")

        if new_status == report.status:
            return Response({"detail": "The report already has that status."},
                            status=http_status.HTTP_400_BAD_REQUEST)

        old_status = report.status
        report.status = new_status
        if new_status == ReportStatus.RESOLVED:
            report.resolved_at = timezone.now()
        elif new_status == ReportStatus.CLOSED:
            report.closed_at = timezone.now()
        else:
            report.resolved_at = None
            report.closed_at = None
        report.last_activity_at = timezone.now()
        report.save(update_fields=["status", "resolved_at", "closed_at", "last_activity_at", "updated_at"])

        create_status_entry(report, old_status, new_status, request.user, note)
        record("report.status_changed", actor=request.user, target=report, request=request,
               from_status=old_status, to_status=new_status)

        if new_status in CLOSED_REPORT_STATUSES:
            # Closing the case ends the assignment workflow: an offer to take it
            # must not survive the report it is about.
            services.cancel_pending_transfers(
                report,
                request.user,
                "The report was resolved or closed.",
                request=request,
            )

        notify(
            report.submitted_by,
            Notification.Kind.REPORT_UPDATE,
            f"Report {report.report_number} is now {report.get_status_display()}",
            "Open the report to see the latest update.",
            report,
        )

        return Response(StaffReportDetailSerializer(report, context={"request": request}).data)


class StaffReportAssignView(APIView):
    """Oversight reassignment — an intervention, not the normal workflow.

    Ordinary reports are claimed from the pool. This endpoint exists so a
    coordinator can resolve an assignment problem, and it always keeps a reason
    and an audit entry.
    """

    permission_classes = [IsCoordinatorOrAdmin]

    def post(self, request, pk):
        require_permission(
            request.user,
            "oversight.reassign",
            "Your role cannot reassign reports.",
        )
        report = get_object_or_404(Report, pk=pk)
        serializer = AssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        assignee = serializer.validated_data.get("assigned_to")
        reason = (
            serializer.validated_data.get("reason")
            or serializer.validated_data.get("note")
            or ""
        ).strip()

        report, _ = services.assign_report(
            request.user, report, assignee, reason, request=request
        )
        return Response(
            StaffReportDetailSerializer(report, context={"request": request}).data
        )


class StaffReportAcknowledgeView(APIView):
    """The assignee confirms they have picked the report up."""

    permission_classes = [IsStaffMember]

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if report.assigned_to_id != request.user.pk:
            raise PermissionDenied("Only the assigned handler can acknowledge this report.")
        if report.acknowledged_at is None:
            report.acknowledged_at = timezone.now()
            report.acknowledged_by = request.user
            report.save(
                update_fields=["acknowledged_at", "acknowledged_by", "updated_at"]
            )
            record("report.acknowledged", actor=request.user, target=report, request=request)
        return Response(
            StaffReportDetailSerializer(report, context={"request": request}).data
        )


class StaffReportPriorityView(APIView):
    """Manual priority change. Reasons are required and always audited."""

    permission_classes = [IsCoordinatorOrAdmin]

    @transaction.atomic
    def post(self, request, pk):
        require_permission(
            request.user,
            "investigation.escalate",
            "Your role cannot change report priority.",
        )
        report = get_object_or_404(Report, pk=pk)
        if has_conflict(request.user, report):
            raise PermissionDenied("You are named in this report and cannot manage it.")
        serializer = PriorityUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_priority = serializer.validated_data["priority"]
        reason = serializer.validated_data["reason"].strip()

        if new_priority == report.priority:
            return Response(
                {"detail": "The report already has that priority."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        old_priority = report.priority
        is_escalation = PRIORITY_RANK[new_priority] > PRIORITY_RANK[old_priority]
        report.priority = new_priority
        report.last_activity_at = timezone.now()
        report.save(update_fields=["priority", "last_activity_at", "updated_at"])
        ReportPriorityChange.objects.create(
            report=report,
            from_priority=old_priority,
            to_priority=new_priority,
            changed_by=request.user,
            changed_by_name=request.user.display_name,
            reason=reason,
            is_escalation=is_escalation,
        )
        record(
            "report.priority_changed",
            actor=request.user,
            target=report,
            request=request,
            from_priority=old_priority,
            to_priority=new_priority,
            reason=reason,
            is_escalation=is_escalation,
        )

        if report.assigned_to_id:
            notify(
                report.assigned_to,
                Notification.Kind.REPORT_UPDATE,
                f"Report {report.report_number} priority is now {report.get_priority_display()}",
                reason,
                report,
            )
        if is_escalation and new_priority in {Priority.HIGH, Priority.CRITICAL}:
            notify_coordinators(
                Notification.Kind.CRITICAL_ESCALATION,
                f"Report {report.report_number} escalated to {report.get_priority_display()}",
                reason,
                report,
            )

        return Response(
            StaffReportDetailSerializer(report, context={"request": request}).data
        )


class StaffReportRecommendationsView(APIView):
    """Eligible staff suggestions for the coordinator. Never auto-assigns."""

    permission_classes = [IsCoordinatorOrAdmin]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if has_conflict(request.user, report):
            raise PermissionDenied("You are named in this report and cannot manage it.")
        return Response(
            {
                "report": report.pk,
                "category_department": report.category.default_department,
                "recommendations": recommend_assignees(report),
            }
        )


class StaffReportInvolvedView(APIView):
    """Coordinators and administrators record which staff a report is about."""

    permission_classes = [IsCoordinatorOrAdmin]

    @transaction.atomic
    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if has_conflict(request.user, report):
            raise PermissionDenied("You are named in this report and cannot manage it.")
        serializer = InvolvedStaffUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        staff = serializer.validated_data.get("involved_staff", [])
        # Naming the current handler would strip their access and strand the
        # case, so the coordinator has to reassign first.
        if report.assigned_to_id and any(
            person.pk == report.assigned_to_id for person in staff
        ):
            raise ValidationError(
                {
                    "involved_staff": (
                        "Reassign this report before naming its current handler "
                        "as involved."
                    )
                }
            )
        report.involved_staff.set(staff)
        record("report.involved_updated", actor=request.user, target=report, request=request,
               staff_ids=[person.pk for person in staff])
        return Response(
            StaffReportDetailSerializer(report, context={"request": request}).data
        )


class StaffConversationListView(APIView):
    """Conversations (one per report thread) the viewer is allowed to see.

    Scoping is the report scope itself, so a conversation is never visible to
    someone who could not open its report. Reports with no messages have no
    conversation and are left out; they can still be opened directly by id so
    the first reply can be started from a report.
    """

    permission_classes = [IsStaffMember]

    def get(self, request):
        latest = ReportMessage.objects.filter(report=OuterRef("pk")).order_by(
            "-created_at"
        )
        has_messages = ReportMessage.objects.filter(report=OuterRef("pk"))

        queryset = (
            scoped_reports(request.user)
            .select_related("category", "assigned_to")
            .filter(Exists(has_messages))
            .annotate(
                thread_message_count=Count("messages", distinct=True),
                thread_unread_count=Count(
                    "messages",
                    filter=Q(
                        messages__sender_role=SenderRole.STUDENT,
                        messages__read_by_staff_at__isnull=True,
                    ),
                    distinct=True,
                ),
                last_message_body=Subquery(latest.values("body")[:1]),
                last_message_at=Subquery(latest.values("created_at")[:1]),
                last_message_role=Subquery(latest.values("sender_role")[:1]),
                last_message_internal=Subquery(latest.values("is_internal")[:1]),
                last_message_sender=Subquery(latest.values("sender_name_snapshot")[:1]),
            )
            .order_by(F("last_message_at").desc(nulls_last=True), "-id")
        )

        state = (request.query_params.get("state") or "").strip().lower()
        if state == "active":
            queryset = queryset.exclude(status__in=CLOSED_REPORT_STATUSES)
        elif state == "closed":
            queryset = queryset.filter(status__in=CLOSED_REPORT_STATUSES)

        # Searching never touches the reporter: names are not in this index, so
        # an anonymous student cannot be found by typing their name.
        search = (request.query_params.get("search") or "").strip()
        if search:
            condition = Q(title__icontains=search) | Q(category__name__icontains=search)
            digits = search.lstrip("#")
            if digits.isdigit():
                condition |= Q(report_number=int(digits))
            queryset = queryset.filter(condition)

        return paginated(request, queryset, StaffConversationSerializer)


class StaffConversationDetailView(APIView):
    """One conversation, addressable directly so a report can link to it."""

    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(
            Report.objects.select_related("category", "assigned_to"), pk=pk
        )
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not available to you.")
        return Response(
            StaffConversationSerializer(report, context={"request": request}).data
        )


class StaffMessageView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not available to you.")
        messages = report.messages.select_related("sender")
        report.messages.filter(
            sender_role=SenderRole.STUDENT, read_by_staff_at__isnull=True
        ).update(read_by_staff_at=timezone.now())
        return Response(StaffMessageSerializer(messages, many=True).data)

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_manage_report(request.user, report):
            raise PermissionDenied("Assign this report to yourself before replying.")
        # Internal notes and student-visible replies are separate capabilities.
        require_permission(
            request.user,
            "investigation.add_notes"
            if bool(request.data.get("is_internal"))
            else "investigation.send_messages",
            "Your role cannot post this kind of message.",
        )
        if report.status in CLOSED_REPORT_STATUSES:
            # Closure follows the report lifecycle: the thread is kept, but a
            # resolved or closed report must be reopened before it continues.
            return Response(
                {"detail": "This conversation is closed. Reopen the report to reply."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_internal = bool(serializer.validated_data.get("is_internal"))

        message = ReportMessage.objects.create(
            report=report,
            sender=request.user,
            sender_role=SenderRole.STAFF,
            sender_name_snapshot=request.user.display_name,
            body=serializer.validated_data["body"],
            is_internal=is_internal,
        )
        report.touch()
        record("report.internal_note" if is_internal else "report.staff_message",
               actor=request.user, target=report, request=request)

        if not is_internal:
            notify(
                report.submitted_by,
                Notification.Kind.NEW_MESSAGE,
                f"New reply on report {report.report_number}",
                "Open the report to read the message.",
                report,
            )

        return Response(StaffMessageSerializer(message).data, status=http_status.HTTP_201_CREATED)


class StaffReportHistoryView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not available to you.")
        return Response(StaffReportDetailSerializer(report, context={"request": request}).data["status_history"])
