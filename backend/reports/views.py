"""
Report API.

Student surface            Staff surface
/api/reports/              /api/reports/staff/
/api/reports/<id>/         /api/reports/staff/<id>/
/api/reports/<id>/messages/    /api/reports/staff/<id>/status/
/api/reports/track/<code>/     /api/reports/staff/<id>/assign/
/api/reports/attachments/<id>/ /api/reports/staff/<id>/messages/
                                /api/reports/staff/<id>/history/
"""

from pathlib import Path

from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status as http_status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Notification, Role
from audit.services import record
from reports.models import (
    Category,
    Report,
    ReportAttachment,
    ReportMessage,
    ReportStatus,
    ReportType,
    SenderRole,
)
from reports.permissions import (
    IsAdministrator,
    IsStaffMember,
    IsStudent,
    can_manage_report,
    can_view_report,
    scoped_reports,
)
from reports.serializers import (
    AssignSerializer,
    AttachmentSerializer,
    CategorySerializer,
    MessageCreateSerializer,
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
from reports.validators import validate_attachments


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
    if params.get("category"):
        value = params["category"]
        if value.isdigit():
            queryset = queryset.filter(category_id=int(value))
        else:
            queryset = queryset.filter(category__slug=value)
    if params.get("search"):
        term = params["search"].strip()
        queryset = queryset.filter(
            Q(title__icontains=term)
            | Q(description__icontains=term)
            | Q(report_number__icontains=term)
        )
    ordering = params.get("ordering", "-created_at")
    if ordering.lstrip("-") in {"created_at", "updated_at", "last_activity_at", "status"}:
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

        filename = attachment.original_name or Path(attachment.file.name).name
        return FileResponse(
            attachment.file.open("rb"), as_attachment=True, filename=filename
        )


# --- student ----------------------------------------------------------------
class StudentReportListCreateView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        queryset = (
            Report.objects.filter(submitted_by=request.user)
            .select_related("category")
            .prefetch_related("attachments")
        )
        return paginated(request, filtered_reports(queryset, request), StudentReportSerializer)

    def post(self, request):
        serializer = ReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        files = request.FILES.getlist("attachments")
        validate_attachments(files)

        data = serializer.validated_data
        report = Report.objects.create(
            report_type=data["report_type"],
            category=data["category"],
            title=data["title"].strip(),
            description=data["description"].strip(),
            submitted_by=request.user,
        )
        for upload in files:
            ReportAttachment.objects.create(
                report=report,
                kind=kind_for_filename(upload.name),
                file=upload,
                original_name=upload.name[:255],
                mime_type=getattr(upload, "content_type", "")[:120],
                size_bytes=getattr(upload, "size", 0),
                uploaded_by=request.user,
            )

        create_status_entry(report, "", ReportStatus.SUBMITTED, request.user, "Report submitted")
        record("report.created", actor=request.user, target=report, request=request,
               report_type=report.report_type)

        return Response(
            StudentReportSerializer(report, context={"request": request}).data,
            status=http_status.HTTP_201_CREATED,
        )


class StudentReportDetailView(APIView):
    permission_classes = [IsStudent]

    def get(self, request, pk):
        report = get_object_or_404(
            Report.objects.select_related("category").prefetch_related("attachments"),
            pk=pk,
            submitted_by=request.user,
        )
        return Response(StudentReportSerializer(report, context={"request": request}).data)


class StudentReportTrackView(APIView):
    """Look a report up by its tracking code — still only your own reports."""

    permission_classes = [IsStudent]

    def get(self, request, code):
        report = get_object_or_404(
            Report.objects.select_related("category").prefetch_related("attachments"),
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
        return Response(StudentMessageSerializer(messages, many=True).data)

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk, submitted_by=request.user)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        message = ReportMessage.objects.create(
            report=report,
            sender=request.user,
            sender_role=SenderRole.STUDENT,
            body=serializer.validated_data["body"],
            is_internal=False,  # students can never write internal notes
        )
        report.touch()
        record("report.student_message", actor=request.user, target=report, request=request)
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
        queryset = scoped_reports(request.user, queryset)

        scope = request.query_params.get("assigned")
        if scope == "me":
            queryset = queryset.filter(assigned_to=request.user)
        elif scope == "unassigned":
            queryset = queryset.filter(assigned_to__isnull=True)

        return paginated(request, filtered_reports(queryset, request), StaffReportListSerializer)


class StaffReportDetailView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(
            Report.objects.select_related(
                "category", "submitted_by__student_record", "assigned_to"
            ).prefetch_related("attachments", "status_history__changed_by"),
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

        Notification.objects.create(
            user=report.submitted_by,
            kind=Notification.Kind.REPORT_UPDATE,
            title=f"Report {report.report_number} is now {report.get_status_display()}",
            body="Open the report to see the latest update.",
            report=report,
        )

        return Response(StaffReportDetailSerializer(report, context={"request": request}).data)


class StaffReportAssignView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        serializer = AssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        assignee = serializer.validated_data.get("assigned_to")
        previous = report.assigned_to
        report.assigned_to = assignee
        report.last_activity_at = timezone.now()
        report.save(update_fields=["assigned_to", "last_activity_at", "updated_at"])

        record("report.assigned", actor=request.user, target=report, request=request,
               from_user=previous.pk if previous else None,
               to_user=assignee.pk if assignee else None)

        if assignee and assignee.pk != request.user.pk:
            Notification.objects.create(
                user=assignee,
                kind=Notification.Kind.SYSTEM,
                title=f"Report {report.report_number} assigned to you",
                body=report.title,
                report=report,
            )

        return Response(StaffReportDetailSerializer(report, context={"request": request}).data)


class StaffMessageView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not assigned to you.")
        messages = report.messages.select_related("sender")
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
            body=serializer.validated_data["body"],
            is_internal=is_internal,
        )
        report.touch()
        record("report.internal_note" if is_internal else "report.staff_message",
               actor=request.user, target=report, request=request)

        if not is_internal:
            Notification.objects.create(
                user=report.submitted_by,
                kind=Notification.Kind.NEW_MESSAGE,
                title=f"New reply on report {report.report_number}",
                body="Open the report to read the message.",
                report=report,
            )

        return Response(StaffMessageSerializer(message).data, status=http_status.HTTP_201_CREATED)


class StaffReportHistoryView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        if not can_view_report(request.user, report):
            raise PermissionDenied("That report is not assigned to you.")
        return Response(StaffReportDetailSerializer(report, context={"request": request}).data["status_history"])
