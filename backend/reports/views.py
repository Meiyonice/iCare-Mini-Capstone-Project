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
from django.db.models import Count, Q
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

from accounts.models import Notification, Role, User
from audit.services import record
from reports.models import (
    Category,
    Priority,
    Report,
    ReportAssignment,
    ReportAttachment,
    ReportMessage,
    ReportPriorityChange,
    ReportStatus,
    ReportType,
    SenderRole,
    generate_secret_code,
)
from reports.permissions import (
    IsCoordinatorOrAdmin,
    IsStaffMember,
    IsStudent,
    can_manage_report,
    can_view_report,
    has_conflict,
    scoped_reports,
)
from reports.recommendations import recommend_assignees
from reports.serializers import (
    AssignSerializer,
    AttachmentSerializer,
    CategorySerializer,
    InvolvedStaffUpdateSerializer,
    MessageCreateSerializer,
    PriorityUpdateSerializer,
    ReportCreateSerializer,
    StaffMessageSerializer,
    StaffReportDetailSerializer,
    StaffReportListSerializer,
    StatusUpdateSerializer,
    StudentMessageSerializer,
    StudentReportSerializer,
    create_status_entry,
    kind_for_filename,
)
from reports.throttles import ReportLookupThrottle
from reports.validators import validate_attachments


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


def notify(user, kind, title, body="", report=None, dedupe_key=None):
    if user is None:
        return None
    return Notification.objects.create(
        user=user,
        kind=kind,
        title=title,
        body=body,
        report=report,
        dedupe_key=dedupe_key,
    )


def notify_admins(kind, title, body="", report=None):
    for admin in User.objects.filter(
        role=Role.ADMIN, is_active=True, deleted_at__isnull=True
    ):
        notify(admin, kind, title, body, report)


def notify_coordinators(kind, title, body="", report=None, dedupe_key=None):
    for coordinator in User.objects.filter(
        role=Role.COORDINATOR, is_active=True, deleted_at__isnull=True
    ):
        notify(
            coordinator,
            kind,
            title,
            body,
            report,
            dedupe_key=f"{dedupe_key}:{coordinator.pk}" if dedupe_key else None,
        )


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

        data = serializer.validated_data
        plain_secret = generate_secret_code()
        saved_paths = []

        try:
            with transaction.atomic():
                report = Report.objects.create(
                    report_type=data["report_type"],
                    category=data["category"],
                    title=data["title"].strip(),
                    description=data["description"].strip(),
                    submitted_by=request.user,
                    secret_hash=make_password(plain_secret),
                )
                for upload in files:
                    attachment = ReportAttachment.objects.create(
                        report=report,
                        kind=kind_for_filename(upload.name),
                        file=upload,
                        original_name=upload.name[:255],
                        mime_type=getattr(upload, "content_type", "")[:120],
                        size_bytes=getattr(upload, "size", 0),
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
        )

        # Personnel see assigned work plus the unassigned queue; admins see all.
        # Both lose any report that names them as a subject.
        queryset = scoped_reports(request.user, queryset)

        return paginated(request, filtered_reports(queryset, request), StaffReportListSerializer)


class StaffReportDetailView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(
            Report.objects.select_related(
                "category", "submitted_by__student_record", "assigned_to"
            ).prefetch_related(
                "attachments", "status_history__changed_by", "involved_staff",
                "assignment_history__from_user", "assignment_history__to_user",
                "priority_history",
            ),
            pk=pk,
        )
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not assigned to you.")

        record("report.viewed", actor=request.user, target=report, request=request,
               report_type=report.report_type)
        return Response(StaffReportDetailSerializer(report, context={"request": request}).data)


class StaffReportStatusView(APIView):
    permission_classes = [IsStaffMember]

    def post(self, request, pk):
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

        notify(
            report.submitted_by,
            Notification.Kind.REPORT_UPDATE,
            f"Report {report.report_number} is now {report.get_status_display()}",
            "Open the report to see the latest update.",
            report,
        )

        return Response(StaffReportDetailSerializer(report, context={"request": request}).data)


class StaffReportAssignView(APIView):
    """Coordinator-approved assignment. Administrators may also act here."""

    permission_classes = [IsCoordinatorOrAdmin]

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if has_conflict(request.user, report):
            raise PermissionDenied("You are named in this report and cannot manage it.")
        serializer = AssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        assignee = serializer.validated_data.get("assigned_to")
        if assignee and has_conflict(assignee, report):
            raise ValidationError(
                {"assigned_to": "That staff member is named in the report and cannot be assigned."}
            )
        previous = report.assigned_to
        if previous and assignee and previous.pk == assignee.pk:
            return Response(
                StaffReportDetailSerializer(report, context={"request": request}).data
            )

        reason = (
            serializer.validated_data.get("reason")
            or serializer.validated_data.get("note")
            or ""
        ).strip()
        if previous and previous.pk != (assignee.pk if assignee else None) and not reason:
            raise ValidationError(
                {"reason": "Give a reason for reassigning this report."}
            )

        report.assigned_to = assignee
        report.assigned_at = timezone.now() if assignee else None
        # A new handler starts the acknowledgement clock again.
        report.acknowledged_at = None
        report.acknowledged_by = None
        report.last_activity_at = timezone.now()
        report.save(
            update_fields=[
                "assigned_to", "assigned_at", "acknowledged_at",
                "acknowledged_by", "last_activity_at", "updated_at",
            ]
        )

        ReportAssignment.objects.create(
            report=report,
            from_user=previous,
            to_user=assignee,
            assigned_by=request.user,
            assigned_by_name=request.user.display_name,
            reason=reason,
        )
        record(
            "report.assigned",
            actor=request.user,
            target=report,
            request=request,
            from_user=previous.pk if previous else None,
            to_user=assignee.pk if assignee else None,
            reason=reason,
        )

        if assignee and assignee.pk != request.user.pk:
            notify(
                assignee,
                Notification.Kind.REPORT_ASSIGNED,
                f"Report {report.report_number} assigned to you",
                report.title,
                report,
            )
        if previous and previous.pk != (assignee.pk if assignee else None):
            notify(
                previous,
                Notification.Kind.REASSIGNMENT,
                f"Report {report.report_number} was reassigned",
                reason or "A coordinator moved this report to another handler.",
                report,
            )

        return Response(StaffReportDetailSerializer(report, context={"request": request}).data)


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

    def post(self, request, pk):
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

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        serializer = InvolvedStaffUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        staff = serializer.validated_data.get("involved_staff", [])
        report.involved_staff.set(staff)
        record("report.involved_updated", actor=request.user, target=report, request=request,
               staff_ids=[person.pk for person in staff])
        return Response(
            StaffReportDetailSerializer(report, context={"request": request}).data
        )


class StaffMessageView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not assigned to you.")
        messages = report.messages.select_related("sender")
        report.messages.filter(
            sender_role=SenderRole.STUDENT, read_by_staff_at__isnull=True
        ).update(read_by_staff_at=timezone.now())
        return Response(StaffMessageSerializer(messages, many=True).data)

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_manage_report(request.user, report):
            raise PermissionDenied("Assign this report to yourself before replying.")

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
            raise PermissionDenied("That report is not assigned to you.")
        return Response(StaffReportDetailSerializer(report, context={"request": request}).data["status_history"])
