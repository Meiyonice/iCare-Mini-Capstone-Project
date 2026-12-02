"""Identity disclosure endpoints.

Every endpoint is gated on the explicit ``safeguarding_approver`` flag *and*
an administrator/coordinator role. The flag is assigned separately from the
role and every change is audited.
"""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Notification, Role
from audit.services import record
from disclosure.models import DisclosureRequest, DisclosureStatus
from disclosure.serializers import (
    DisclosureAccessLogSerializer,
    DisclosureCreateSerializer,
    DisclosureDecisionSerializer,
    DisclosureRequestSerializer,
    DisclosureRevokeSerializer,
    IdentitySerializer,
)
from disclosure.services import (
    active_request_for,
    approve,
    can_decide,
    can_request,
    can_view_identity,
    deny,
    is_approver,
    log_identity_access,
    notify_approvers,
    pending_request_for,
    revoke,
)
from reports.models import Report, ReportType
from reports.permissions import can_view_report, scoped_reports


class IsSafeguardingApprover(BasePermission):
    message = "Only safeguarding approvers may use identity disclosure."

    def has_permission(self, request, view):
        return is_approver(request.user)


def visible_requests(user):
    return DisclosureRequest.objects.filter(
        report__in=scoped_reports(user)
    ).select_related("report", "requested_by", "decided_by")


class DisclosureRequestListView(APIView):
    permission_classes = [IsSafeguardingApprover]

    def get(self, request):
        queryset = visible_requests(request.user)
        status_filter = request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        report_id = request.query_params.get("report")
        if report_id:
            queryset = queryset.filter(report_id=report_id)
        only_mine = request.query_params.get("mine")
        if only_mine == "true":
            queryset = queryset.filter(requested_by=request.user)
        only_pending = request.query_params.get("pending")
        if only_pending == "true":
            queryset = queryset.filter(status=DisclosureStatus.PENDING).exclude(
                requested_by=request.user
            )
        serializer = DisclosureRequestSerializer(
            queryset[:100], many=True, context={"request": request}
        )
        return Response(serializer.data)

    def post(self, request):
        serializer = DisclosureCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = get_object_or_404(Report, pk=serializer.validated_data["report"])

        if not can_request(request.user, report):
            return Response(
                {
                    "detail": (
                        "Identity disclosure applies only to anonymous reports you can "
                        "already access, and requires the safeguarding approver permission."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        if active_request_for(report) is not None:
            return Response(
                {"detail": "An identity disclosure is already active for this report."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if pending_request_for(report) is not None:
            return Response(
                {"detail": "An identity disclosure request is already awaiting a decision."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        disclosure = DisclosureRequest.objects.create(
            report=report,
            requested_by=request.user,
            requested_by_name=request.user.display_name,
            requested_by_account=request.user.username,
            reason=serializer.validated_data["reason"].strip(),
        )
        record(
            "disclosure.requested",
            actor=request.user,
            target=report,
            request=request,
            disclosure=disclosure.pk,
            reason=disclosure.reason,
        )
        notify_approvers(
            Notification.Kind.DISCLOSURE_REQUEST,
            f"Identity disclosure requested for report {report.report_number}",
            f"{request.user.display_name}: {disclosure.reason}",
            report,
            exclude_pk=request.user.pk,
        )
        return Response(
            DisclosureRequestSerializer(disclosure, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class DisclosureRequestDetailView(APIView):
    permission_classes = [IsSafeguardingApprover]

    def get(self, request, pk):
        disclosure = get_object_or_404(
            visible_requests(request.user), pk=pk
        )
        return Response(
            DisclosureRequestSerializer(disclosure, context={"request": request}).data
        )


class DisclosureApproveView(APIView):
    permission_classes = [IsSafeguardingApprover]

    def post(self, request, pk):
        disclosure = get_object_or_404(DisclosureRequest, pk=pk)
        if not can_decide(request.user, disclosure):
            return Response(
                {
                    "detail": (
                        "A second safeguarding approver must decide this request, and "
                        "it must still be pending."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = DisclosureDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        approve(
            disclosure,
            request.user,
            serializer.validated_data.get("note", "").strip(),
            request,
        )
        return Response(
            DisclosureRequestSerializer(disclosure, context={"request": request}).data
        )


class DisclosureDenyView(APIView):
    permission_classes = [IsSafeguardingApprover]

    def post(self, request, pk):
        disclosure = get_object_or_404(DisclosureRequest, pk=pk)
        if not can_decide(request.user, disclosure):
            return Response(
                {
                    "detail": (
                        "A second safeguarding approver must decide this request, and "
                        "it must still be pending."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = DisclosureDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        deny(
            disclosure,
            request.user,
            serializer.validated_data.get("note", "").strip(),
            request,
        )
        return Response(
            DisclosureRequestSerializer(disclosure, context={"request": request}).data
        )


class DisclosureRevokeView(APIView):
    permission_classes = [IsSafeguardingApprover]

    def post(self, request, pk):
        disclosure = get_object_or_404(DisclosureRequest, pk=pk)
        allowed = request.user.role == Role.ADMIN or request.user.pk in {
            disclosure.requested_by_id,
            disclosure.decided_by_id,
        }
        if not allowed:
            return Response(
                {"detail": "Only the requester, approver or an administrator can revoke this."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if disclosure.status not in {
            DisclosureStatus.APPROVED,
            DisclosureStatus.PENDING,
        }:
            return Response(
                {"detail": "Only a pending or approved disclosure can be revoked."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = DisclosureRevokeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        revoke(disclosure, request.user, serializer.validated_data["reason"].strip(), request)
        return Response(
            DisclosureRequestSerializer(disclosure, context={"request": request}).data
        )


class DisclosureIdentityView(APIView):
    """The single endpoint that returns the reporter's identity."""

    permission_classes = [IsSafeguardingApprover]

    def post(self, request, pk):
        disclosure = get_object_or_404(
            DisclosureRequest.objects.select_related("report", "requested_by"), pk=pk
        )
        if disclosure.report.report_type != ReportType.ANONYMOUS:
            return Response(
                {"detail": "Identity disclosure applies to anonymous reports only."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not can_view_identity(request.user, disclosure):
            return Response(
                {
                    "detail": (
                        "This approval is not open to you, has expired, or was revoked."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        student = disclosure.report.submitted_by
        if student is None:
            return Response(
                {"detail": "The reporter account no longer exists."},
                status=status.HTTP_404_NOT_FOUND,
            )

        log_identity_access(disclosure, request.user, request)
        record_data = student.student_record if hasattr(student, "student_record") else None
        payload = {
            "full_name": student.full_name or student.display_name,
            "student_id": record_data.student_id if record_data else None,
            "account_id": student.username,
            "program": record_data.program if record_data else None,
            "year_level": record_data.year_level if record_data else None,
            "enrollment_status": record_data.enrollment_status if record_data else None,
            "disclosure": disclosure.pk,
            "access_expires_at": disclosure.access_expires_at,
            "status": DisclosureStatus.APPROVED,
        }
        logs = disclosure.access_logs.all()[:50]
        return Response(
            {
                "identity": IdentitySerializer(payload).data,
                "access_logs": DisclosureAccessLogSerializer(logs, many=True).data,
                "warning": (
                    "Identity disclosure is logged. Use this information only for the "
                    "safeguarding response described in the request."
                ),
            }
        )


class ReportDisclosureStatusView(APIView):
    """What the current approver may do about this report's anonymity."""

    permission_classes = [IsSafeguardingApprover]

    def get(self, request, report_id):
        report = get_object_or_404(Report, pk=report_id)
        if not can_view_report(request.user, report):
            return Response(
                {"detail": "That report is outside your scope."},
                status=status.HTTP_403_FORBIDDEN,
            )
        requests = report.disclosure_requests.select_related(
            "requested_by", "decided_by"
        )
        active = active_request_for(report)
        pending = pending_request_for(report)
        return Response(
            {
                "report": report.pk,
                "is_anonymous": report.report_type == ReportType.ANONYMOUS,
                "can_request": (
                    can_request(request.user, report)
                    and active is None
                    and pending is None
                ),
                "has_active": active is not None,
                "has_pending": pending is not None,
                "active_request": (
                    DisclosureRequestSerializer(
                        active, context={"request": request}
                    ).data
                    if active
                    else None
                ),
                "pending_request": (
                    DisclosureRequestSerializer(
                        pending, context={"request": request}
                    ).data
                    if pending
                    else None
                ),
                "requests": DisclosureRequestSerializer(
                    requests, many=True, context={"request": request}
                ).data,
                "server_time": timezone.now(),
            }
        )
