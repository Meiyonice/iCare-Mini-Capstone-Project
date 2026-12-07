"""Export endpoints: options, preview, download.

Every request is validated and scoped on the server. The browser sends the same
configuration it shows on screen, but nothing in it is trusted: columns are
checked against the catalog, the date range against the period rules, and the
rows against the signed-in account's scope.
"""

from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status as http_status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record
from reports import exports
from reports.permissions import IsStaffMember


def _params(request):
    """Merge query parameters and a JSON body, query taking precedence."""
    merged = {}

    def absorb(source):
        if not source:
            return
        if hasattr(source, "lists"):
            for key, values in source.lists():
                merged[key] = _scalar(values)
        elif isinstance(source, dict):
            for key, value in source.items():
                merged[key] = _scalar(value if isinstance(value, (list, tuple)) else [value])

    absorb(getattr(request, "data", None))
    absorb(request.query_params)
    return merged


def _scalar(values):
    """One plain string per parameter; repeated values become a comma list."""
    cleaned = [str(value) for value in values if value is not None and str(value) != ""]
    if not cleaned:
        return ""
    return ",".join(cleaned)


class ExportOptionsView(APIView):
    """The export dialog: what this account may export, and with which fields."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        payload = exports.options(request.user)
        payload["can_export"] = bool(payload["kinds"])
        return Response(payload)


class ExportPreviewView(APIView):
    """Counts and a short sample, so the dialog can say what will be written."""

    permission_classes = [IsStaffMember]

    def post(self, request):
        try:
            config = exports.parse_config(_params(request), request.user)
        except exports.ExportError as exc:
            return Response(
                {"detail": str(exc)}, status=http_status.HTTP_400_BAD_REQUEST
            )

        # A preview only needs a handful of rows; the total is counted over the
        # whole matching set so the dialog can report it exactly.
        preview_config = dict(config)
        if config["kind"] != "dashboard":
            preview_config["limit"] = 5
        dataset = exports.build(preview_config, request.user)

        return Response(
            {
                "kind": config["kind"],
                "label": config["spec"]["label"],
                "range": config["range_label"],
                "date_label": config["date_label"],
                "filters": exports.human_filters(config),
                "total": dataset.total,
                "preview_exported": dataset.exported,
                "requested_limit": config["limit"],
                "will_export": min(dataset.total, config["limit"]) if config["limit"] else dataset.total,
                "truncated": bool(config["limit"]) and dataset.total > config["limit"],
                "columns": dataset.headers,
                "order": config["order"],
                "sample": [dict(zip([c["key"] for c in dataset.headers], row)) for row in dataset.rows[:5]],
                "notes": dataset.notes,
            }
        )


CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class ExportDownloadView(APIView):
    """Build the file, record that it happened, and hand it back as an attachment."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        try:
            config = exports.parse_config(_params(request), request.user)
        except exports.ExportError as exc:
            return Response(
                {"detail": str(exc)}, status=http_status.HTTP_400_BAD_REQUEST
            )

        if config["format"] not in CONTENT_TYPES:
            return Response(
                {"detail": "Choose PDF or Excel as the file format."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        if config["kind"] == "audit" and getattr(request.user, "role", "") != "admin":
            raise PermissionDenied("Only an administrator can export the audit log.")

        dataset = exports.build(config, request.user)
        try:
            if config["format"] == "pdf":
                payload = exports.render_pdf(dataset)
            else:
                payload = exports.render_xlsx(dataset)
        except Exception as exc:  # pragma: no cover - defensive
            # The dialog shows this message instead of a broken download.
            return Response(
                {"detail": f"The file could not be generated: {exc}"},
                status=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # Who exported what, and how much: an export leaves the building, so it
        # belongs in the audit trail.
        record(
            "export.generated",
            actor=request.user,
            request=request,
            kind=config["kind"],
            export_format=config["format"],
            range=config["range_label"],
            rows=dataset.exported,
            total_matching=dataset.total,
            columns=config["columns"],
            filters=config["filters"],
        )

        filename = exports.filename_for(dataset, config["format"])
        response = HttpResponse(payload, content_type=CONTENT_TYPES[config["format"]])
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["X-Exported-Rows"] = str(dataset.exported)
        response["X-Matching-Rows"] = str(dataset.total)
        response["Cache-Control"] = "private, no-store"
        return response


class ExportAuditView(APIView):
    """The most recent exports of the signed-in account, for reassurance."""

    permission_classes = [IsStaffMember]

    def get(self, request):
        from audit.models import AuditLog

        entries = AuditLog.objects.filter(action="export.generated", actor=request.user)[:10]
        return Response(
            [
                {
                    "id": entry.pk,
                    "at": entry.created_at,
                    "kind": entry.metadata.get("kind", ""),
                    "format": entry.metadata.get("export_format", ""),
                    "rows": entry.metadata.get("rows", 0),
                }
                for entry in entries
            ]
        )
