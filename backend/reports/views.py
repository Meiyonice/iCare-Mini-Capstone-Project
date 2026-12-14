"""
Report API.

Student surface                 Staff surface
/api/reports/                   /api/reports/staff/
/api/reports/<id>/              /api/reports/staff/<id>/
/api/reports/<id>/messages/     /api/reports/staff/<id>/status/
/api/reports/attachments/<id>/  /api/reports/staff/<id>/messages/
                                /api/reports/staff/<id>/coordination/
                                /api/reports/staff/coordination/<id>/<action>/
"""

from datetime import timedelta
from pathlib import Path

from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Prefetch, Q, Subquery
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status as http_status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.departments import payload as department_payload
from accounts.models import Notification, SystemSettings
from accounts.permissions import codenames_for
from audit.services import record
from config.query import parse_date_param
from reports import coordination
from reports.catalog import routing_for
from reports.models import (
    CLOSED_REPORT_STATUSES,
    AttachmentKind,
    InvolvementStatus,
    Report,
    ReportAttachment,
    ReportDepartment,
    ReportMessage,
    ReportPriorityChange,
    ReportStatus,
    ReportType,
    SenderRole,
)
from reports.notifications import notify, notify_admins, notify_department
from reports.realtime import broadcast_report_event
from reports.permissions import (
    IsAdministrator,
    IsStaffMember,
    IsStudent,
    can_add_internal_note,
    can_request_coordination,
    can_reply,
    can_update_status,
    can_view_report,
    department_of,
    require_permission,
    scoped_reports,
)
from reports.serializers import (
    AttachmentSerializer,
    CategorySerializer,
    CoordinationCreateSerializer,
    CoordinationDecisionSerializer,
    CoordinationInvitationSerializer,
    DepartmentInvolvementSerializer,
    MessageCreateSerializer,
    PriorityUpdateSerializer,
    ReportCreateSerializer,
    StaffConversationSerializer,
    StaffMessageSerializer,
    StaffReportDetailSerializer,
    StaffReportListSerializer,
    StatusUpdateSerializer,
    StudentMessageSerializer,
    StudentReportSerializer,
    create_status_entry,
    kind_for_filename,
)
from reports.models import Category, Priority
from reports.validators import sanitise_attachments, validate_attachments

PRIORITY_RANK = {
    Priority.LOW: 0,
    Priority.NORMAL: 1,
    Priority.HIGH: 2,
    Priority.CRITICAL: 3,
}

STAFF_PREFETCH = (
    "categories",
    "involvements",
    "attachments",
    "status_history__changed_by",
    "priority_history",
)


def paginated(request, queryset, serializer_class):
    paginator = PageNumberPagination()
    page = paginator.paginate_queryset(queryset, request)
    serializer = serializer_class(page, many=True, context={"request": request})
    return paginator.get_paginated_response(serializer.data)


def filtered_reports(queryset, request):
    """Filters shared by the staff list and the dashboard queues."""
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
            queryset = queryset.filter(categories__id=int(value))
        else:
            queryset = queryset.filter(categories__slug=value)
        queryset = queryset.distinct()
    if params.get("department"):
        queryset = queryset.filter(owning_department=params["department"])
    if params.get("staff_involved") in {"1", "true"}:
        queryset = queryset.filter(staff_involved=True)
    # Dashboard cards open the exact set they counted. "awaiting_reply" mirrors
    # the statistics query (any unread student message, whatever the status),
    # and "overdue" mirrors the two handling targets in SystemSettings.
    if params.get("awaiting_reply") in {"1", "true"}:
        queryset = queryset.filter(
            messages__sender_role=SenderRole.STUDENT,
            messages__read_by_staff_at__isnull=True,
        ).distinct()
    if params.get("overdue") == "response":
        settings_obj = SystemSettings.load()
        cutoff = timezone.now() - timedelta(hours=settings_obj.acknowledge_within_hours)
        queryset = queryset.exclude(status__in=CLOSED_REPORT_STATUSES).filter(
            status=ReportStatus.SUBMITTED, created_at__lt=cutoff
        )
    if params.get("overdue") == "followup":
        settings_obj = SystemSettings.load()
        cutoff = timezone.now() - timedelta(hours=settings_obj.followup_within_hours)
        queryset = queryset.exclude(status__in=CLOSED_REPORT_STATUSES).filter(
            last_activity_at__lt=cutoff
        )
    date_from = parse_date_param(params, "date_from")
    date_to = parse_date_param(params, "date_to")
    if date_from:
        queryset = queryset.filter(created_at__date__gte=date_from)
    if date_to:
        queryset = queryset.filter(created_at__date__lte=date_to)
    if params.get("search"):
        term = params["search"].strip()
        condition = (
            Q(title__icontains=term)
            | Q(description__icontains=term)
            | Q(categories__name__icontains=term)
        )
        digits = term.lstrip("#")
        if digits.isdigit():
            condition |= Q(report_number=int(digits))
        queryset = queryset.filter(condition).distinct()
    ordering = params.get("ordering", "-created_at")
    allowed = {"created_at", "updated_at", "last_activity_at", "status", "report_number"}
    if ordering.lstrip("-") in allowed:
        queryset = queryset.order_by(ordering)
    return queryset


# --- shared -----------------------------------------------------------------
class CategoryListView(APIView):
    """The tags a student can pick, with the offices each one routes to."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        categories = Category.objects.filter(is_active=True).prefetch_related("reports")
        return Response(CategorySerializer(categories, many=True).data)


class DepartmentListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(department_payload())


class AttachmentDownloadView(APIView):
    """One evidence file, for a reader allowed to see its report.

    ``?inline=1`` asks for the file in the browser's own viewer instead of a
    download. Only images and PDFs are served that way: anything else keeps the
    attachment disposition, so an uploaded file can never be rendered as a page
    on the API's origin. The permission check is the same either way, and an
    unauthorised reader still gets a 404 rather than a hint that the report
    exists.
    """

    permission_classes = [IsAuthenticated]

    INLINE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".pdf"}

    def get(self, request, pk):
        attachment = get_object_or_404(ReportAttachment.objects.select_related("report"), pk=pk)
        if not can_view_report(request.user, attachment.report):
            # 404, not 403: do not confirm that someone else's report exists.
            raise NotFound("File not found.")

        if request.user.role != "student":
            record("attachment.downloaded", actor=request.user, target=attachment.report,
                   request=request, attachment_id=attachment.pk)

        suffix = Path(attachment.file.name).suffix.lower()
        if attachment.report.report_type == ReportType.ANONYMOUS:
            filename = f"evidence-{attachment.pk}{suffix}"
        else:
            filename = attachment.original_name or Path(attachment.file.name).name

        wants_inline = request.query_params.get("inline") in {"1", "true", "yes"}
        inline = (
            wants_inline
            and suffix in self.INLINE_SUFFIXES
            and (attachment.kind == AttachmentKind.IMAGE or suffix == ".pdf")
        )
        response = FileResponse(
            attachment.file.open("rb"), as_attachment=not inline, filename=filename
        )
        if inline:
            # The browser must not second-guess the declared type, and the file
            # must not run scripts even if it is opened directly.
            response["X-Content-Type-Options"] = "nosniff"
            response["Content-Security-Policy"] = "sandbox"
        return response


# --- student ----------------------------------------------------------------
class StudentReportListCreateView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        queryset = (
            Report.objects.filter(submitted_by=request.user)
            .select_related("related_report")
            .prefetch_related(
                "categories", "attachments", "involvements", "status_history",
                "follow_ups",
                Prefetch(
                    "messages",
                    queryset=ReportMessage.objects.filter(is_internal=False),
                    to_attr="visible_messages",
                ),
            )
            .annotate(
                visible_messages_count=Count(
                    "messages", filter=Q(messages__is_internal=False)
                ),
                unread_messages_count=Count(
                    "messages",
                    filter=Q(
                        messages__is_internal=False,
                        messages__sender_role=SenderRole.STAFF,
                        messages__read_by_student_at__isnull=True,
                    ),
                ),
            )
        )
        return paginated(request, filtered_reports(queryset, request), StudentReportSerializer)

    def post(self, request):
        serializer = ReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        related = data.get("related_report")
        if related is not None and related.submitted_by_id != request.user.pk:
            return Response(
                {"related_report": "You can only follow up on one of your own reports."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        # An anonymous follow-up of a confidential case would link the two in
        # staff payloads, which is exactly the identity the parent protected.
        if (
            related is not None
            and related.report_type == ReportType.CONFIDENTIAL
            and data["report_type"] == ReportType.ANONYMOUS
        ):
            return Response(
                {
                    "report_type": (
                        "A follow-up of a confidential report must also be "
                        "confidential, so the two cases can be linked without "
                        "exposing who filed them."
                    )
                },
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        # A double tap used to create two identical reports. Refuse an exact
        # repeat that arrives within a minute of the first one.
        duplicate = Report.objects.filter(
            submitted_by=request.user,
            title=data["title"].strip(),
            description=data["description"].strip(),
            created_at__gte=timezone.now() - timedelta(minutes=1),
        ).exists()
        if duplicate:
            return Response(
                {"detail": "This report was already submitted. Open My Reports to see it."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        files = request.FILES.getlist("attachments")
        validate_attachments(files)
        # Images are re-encoded before storage so EXIF/GPS metadata cannot
        # identify an anonymous reporter, and a file that claims to be an image
        # but does not decode is rejected rather than stored.
        safe_files = sanitise_attachments(files)

        categories = data["categories"]
        owning, involved = routing_for(
            [category.slug for category in categories], data.get("staff_involved", False)
        )
        saved_paths = []

        try:
            with transaction.atomic():
                report = Report.objects.create(
                    report_type=data["report_type"],
                    title=data["title"].strip(),
                    description=data["description"].strip(),
                    submitted_by=request.user,
                    owning_department=owning,
                    staff_involved=bool(data.get("staff_involved")),
                    related_report=related,
                )
                report.categories.set(categories)
                # Routing is written in the same transaction: a report and the
                # offices that may read it can never disagree.
                coordination.setup_involvements(report, owning, involved, request.user)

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
                       request=request, report_type=report.report_type,
                       department=owning, staff_involved=report.staff_involved)
        except Exception:
            # The transaction rolled back, so remove any evidence already written.
            for path in saved_paths:
                try:
                    Path(path).unlink(missing_ok=True)
                except OSError:
                    pass
            raise

        # The offices on the case hear about it; everyone else does not, and the
        # notification guard re-checks that when it writes each row.
        for code in involved:
            notify_department(
                code,
                Notification.Kind.NEW_REPORT,
                f"New report {report.report_number} for your office",
                report.title,
                report,
            )
        notify_admins(
            Notification.Kind.NEW_REPORT,
            f"New report {report.report_number}",
            f"{report.owning_department_label} · {report.title}"
            + (
                f" · follow-up of #{related.report_number}"
                if related and report.report_type != ReportType.ANONYMOUS
                else ""
            ),
            report,
        )

        return Response(
            StudentReportSerializer(report, context={"request": request}).data,
            status=http_status.HTTP_201_CREATED,
        )


class StudentReportDetailView(APIView):
    permission_classes = [IsStudent]

    def get(self, request, pk):
        report = get_object_or_404(
            Report.objects.select_related("related_report").prefetch_related(
                "categories", "attachments", "involvements", "status_history",
                "follow_ups",
            ).annotate(
                visible_messages_count=Count(
                    "messages", filter=Q(messages__is_internal=False)
                ),
                unread_messages_count=Count(
                    "messages",
                    filter=Q(
                        messages__is_internal=False,
                        messages__sender_role=SenderRole.STAFF,
                        messages__read_by_student_at__isnull=True,
                    ),
                ),
            ),
            pk=pk,
            submitted_by=request.user,
        )
        return Response(StudentReportSerializer(report, context={"request": request}).data)


def _notify_thread(report, title, body):
    """Tell every office actively on the case about a new student message."""
    codes = list(
        ReportDepartment.objects.filter(
            report=report, status=InvolvementStatus.ACTIVE
        ).values_list("department", flat=True)
    )
    for code in codes:
        notify_department(code, Notification.Kind.NEW_MESSAGE, title, body, report)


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
        if report.status in CLOSED_REPORT_STATUSES:
            return Response(
                {
                    "detail": (
                        f"This conversation is closed because the report was "
                        f"{report.get_status_display().lower()}. Submit a new report "
                        "if you need to raise it again."
                    )
                },
                status=http_status.HTTP_400_BAD_REQUEST,
            )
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

        # The reporter already has the POST response. Only the staff side needs
        # the doorbell, and it must not reach the student room.
        broadcast_report_event(report.pk, "message", include_student=False)

        _notify_thread(
            report,
            f"New message from the student on report {report.report_number}",
            "Open the report to reply.",
        )

        return Response(
            StudentMessageSerializer(message).data, status=http_status.HTTP_201_CREATED
        )


# --- staff ------------------------------------------------------------------
def _staff_queryset():
    return Report.objects.select_related("submitted_by__student_record").prefetch_related(
        *STAFF_PREFETCH
    )


class StaffReportListView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request):
        queryset = scoped_reports(request.user, _staff_queryset())
        return paginated(request, filtered_reports(queryset, request), StaffReportListSerializer)


class StaffCapabilitiesView(APIView):
    """What this account may do right now, resolved by the backend.

    The frontend uses it to hide actions it cannot perform; the API enforces the
    same checks on every call, so this endpoint is a convenience, never the gate.
    """

    permission_classes = [IsStaffMember]

    def get(self, request):
        from accounts.permissions import codenames_for as codenames

        permissions = codenames(request.user)
        scope = scoped_reports(request.user)
        open_cases = scope.exclude(status__in=CLOSED_REPORT_STATUSES)
        code = department_of(request.user)
        pending = (
            Report.objects.filter(
                involvements__department=code,
                involvements__status=InvolvementStatus.PENDING,
            ).distinct().count()
            if code
            else 0
        )
        return Response(
            {
                "role": request.user.role,
                "role_label": request.user.get_role_display(),
                "department": code,
                "department_name": request.user.department_label,
                "permissions": sorted(permissions),
                "is_admin": request.user.role == "admin",
                "can_coordinate": "reports.request_coordination" in permissions,
                "can_update_status": "reports.update_status" in permissions,
                "open_cases": open_cases.count(),
                "awaiting_my_office": pending,
                "unread_messages": scope.filter(
                    messages__sender_role=SenderRole.STUDENT,
                    messages__read_by_staff_at__isnull=True,
                ).distinct().count(),
            }
        )


class StaffReportDetailView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(_staff_queryset(), pk=pk)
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
            "reports.update_status",
            "Your role cannot change investigation status.",
        )
        report = get_object_or_404(Report, pk=pk)
        if not can_update_status(request.user, report):
            raise PermissionDenied(
                "Only the office responsible for this report can change its status."
            )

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

        # The reporter's composer and the staff thread both depend on the status
        # (closed conversations cannot be replied to), so tell both sides once
        # the change is committed.
        transaction.on_commit(lambda: broadcast_report_event(report.pk, "status"))

        notify(
            report.submitted_by,
            Notification.Kind.REPORT_UPDATE,
            f"Report {report.report_number} is now {report.get_status_display()}",
            "Open the report to see the latest update.",
            report,
        )

        return Response(StaffReportDetailSerializer(report, context={"request": request}).data)


class StaffReportPriorityView(APIView):
    """Manual priority change. Reasons are required and always audited."""

    permission_classes = [IsStaffMember]

    @transaction.atomic
    def post(self, request, pk):
        require_permission(
            request.user,
            "reports.escalate",
            "Your role cannot change report priority.",
        )
        report = get_object_or_404(Report, pk=pk)
        # Priority is a case decision like status, not a side effect of being
        # invited to help: only the owning office or an administrator may set it.
        if not can_update_status(request.user, report):
            raise PermissionDenied(
                "Only the office handling this report can change its priority."
            )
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

        if is_escalation and new_priority in {Priority.HIGH, Priority.CRITICAL}:
            notify_admins(
                Notification.Kind.CRITICAL_ESCALATION,
                f"Report {report.report_number} is now {report.get_priority_display()}",
                reason,
                report,
            )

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
        latest = ReportMessage.objects.filter(report=OuterRef("pk")).order_by("-created_at")
        has_messages = ReportMessage.objects.filter(report=OuterRef("pk"))

        queryset = (
            scoped_reports(request.user)
            .prefetch_related("categories", "involvements")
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
            condition = Q(title__icontains=search) | Q(categories__name__icontains=search)
            digits = search.lstrip("#")
            if digits.isdigit():
                condition |= Q(report_number=int(digits))
            queryset = queryset.filter(condition).distinct()

        return paginated(request, queryset, StaffConversationSerializer)


class StaffConversationDetailView(APIView):
    """One conversation, addressable directly so a report can link to it."""

    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(_staff_queryset(), pk=pk)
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
        is_internal = bool(request.data.get("is_internal"))

        if is_internal:
            if not can_add_internal_note(request.user, report):
                raise PermissionDenied("Your role cannot add internal notes.")
            require_permission(
                request.user, "reports.add_notes", "Your role cannot add internal notes."
            )
        else:
            if not can_reply(request.user, report):
                raise PermissionDenied("That report is not available to you.")

        if report.status in CLOSED_REPORT_STATUSES:
            return Response(
                {"detail": "This conversation is closed. Reopen the report to reply."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        message = ReportMessage.objects.create(
            report=report,
            sender=request.user,
            sender_role=SenderRole.STAFF,
            sender_department=request.user.department,
            sender_name_snapshot=request.user.display_name,
            body=serializer.validated_data["body"],
            is_internal=is_internal,
        )
        report.touch()
        record("report.internal_note" if is_internal else "report.staff_message",
               actor=request.user, target=report, request=request)

        # An internal note is staff-only; a public reply also reaches the
        # reporter's open conversation.
        broadcast_report_event(report.pk, "message", include_student=not is_internal)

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
        return Response(
            StaffReportDetailSerializer(report, context={"request": request}).data["status_history"]
        )


# --- coordination ------------------------------------------------------------
class StaffCoordinationListView(APIView):
    """Invitations this office sent or received, and the offices on each case."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        code = department_of(request.user)
        direction = request.query_params.get("direction", "incoming")

        rows = ReportDepartment.objects.select_related("report", "requested_by")
        if direction == "incoming":
            # An invitation is addressed to the office even though the report is
            # not readable yet, so this list is not filtered by report scope.
            rows = rows.filter(department=code, status=InvolvementStatus.PENDING)
        elif direction == "sent":
            rows = rows.filter(
                report__owning_department=code, status=InvolvementStatus.PENDING
            )
        else:
            scope = scoped_reports(request.user)
            rows = rows.filter(report__in=scope)
            if direction == "active":
                rows = rows.filter(status=InvolvementStatus.ACTIVE).exclude(role="owner")
            else:
                rows = rows.filter(
                    Q(department=code) | Q(report__owning_department=code)
                )

        return Response(
            {
                "results": CoordinationInvitationSerializer(
                    rows[:100], many=True, context={"request": request}
                ).data,
                "can_request": "reports.request_coordination"
                in codenames_for(request.user),
            }
        )


class StaffReportCoordinationView(APIView):
    """Read the offices on a case, or invite another one."""

    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not available to you.")
        return Response(
            {
                "departments": DepartmentInvolvementSerializer(
                    report.involvements.select_related("requested_by"),
                    many=True,
                    context={"request": request},
                ).data,
                "options": coordination.other_departments(report)
                if can_request_coordination(request.user, report)
                else [],
                "can_request": can_request_coordination(request.user, report),
                "owning_department": report.owning_department,
                "owning_department_name": report.owning_department_label,
            }
        )

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        serializer = CoordinationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        involvement = coordination.request_coordination(
            request.user,
            report,
            serializer.validated_data["department"],
            serializer.validated_data["reason"],
            request=request,
        )
        return Response(
            {
                "detail": (
                    f"{involvement.department_label} has been asked to coordinate. "
                    "They gain access once they accept."
                ),
                "coordination": DepartmentInvolvementSerializer(
                    involvement, context={"request": request}
                ).data,
            },
            status=http_status.HTTP_201_CREATED,
        )


class StaffCoordinationDecisionView(APIView):
    """Accept, decline or withdraw a coordination request."""

    permission_classes = [IsStaffMember]

    def post(self, request, pk, action):
        involvement = get_object_or_404(
            ReportDepartment.objects.select_related("report", "requested_by"), pk=pk
        )
        serializer = CoordinationDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = serializer.validated_data.get("note", "")

        if action == "accept":
            involvement = coordination.accept_coordination(
                request.user, involvement, note=note, request=request
            )
            detail = "Coordination accepted. Your office can now read and reply."
        elif action == "decline":
            involvement = coordination.decline_coordination(
                request.user, involvement, note=note, request=request
            )
            detail = "Coordination declined. The lead office keeps the report."
        elif action == "cancel":
            coordination.cancel_coordination(
                request.user, involvement, note=note, request=request
            )
            return Response({"detail": "Coordination request withdrawn."})
        else:
            raise NotFound("Unknown coordination action.")

        return Response(
            {
                "detail": detail,
                "coordination": DepartmentInvolvementSerializer(
                    involvement, context={"request": request}
                ).data,
            }
        )


class StaffAnalyticsView(APIView):
    """Reports over time, for the dashboard chart and the PDF export.

    The series is built from the same scoped queryset the report list uses, so a
    personnel account sees its office's line and an administrator sees all of
    them — never someone else's numbers.
    """

    permission_classes = [IsStaffMember]

    def get(self, request):
        from reports import analytics
        from accounts.departments import label as office_label

        params = request.query_params
        try:
            start, end, label = analytics.resolve_period(
                params.get("period") or "this_month",
                params.get("date_from"),
                params.get("date_to"),
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)}, status=http_status.HTTP_400_BAD_REQUEST
            )

        reports = scoped_reports(request.user).distinct()
        reports = analytics.in_range(reports, "created_at", start, end)

        for key, field in (
            ("department", "owning_department"),
            ("report_type", "report_type"),
        ):
            if params.get(key):
                reports = reports.filter(**{field: params[key]})
        if params.get("status"):
            reports = reports.filter(
                status__in=[s.strip() for s in params["status"].split(",") if s.strip()]
            )
        if params.get("priority"):
            reports = reports.filter(
                priority__in=[p.strip() for p in params["priority"].split(",") if p.strip()]
            )

        points = analytics.trend(reports, start, end)
        by_department = [
            {
                "department": row["owning_department"],
                "label": office_label(row["owning_department"]),
                "count": row["count"],
            }
            for row in reports.values("owning_department")
            .annotate(count=Count("id"))
            .order_by("-count")
        ]
        by_status = [
            {
                "status": row["status"],
                "label": dict(ReportStatus.choices).get(row["status"], row["status"]),
                "count": row["count"],
            }
            for row in reports.values("status").annotate(count=Count("id")).order_by("-count")
        ]

        return Response(
            {
                "range_label": label,
                "start": start.isoformat() if start else None,
                "end": end.isoformat() if end else None,
                "points": points,
                "summary": analytics.series_summary(points),
                "by_department": by_department,
                "by_status": by_status,
            }
        )
