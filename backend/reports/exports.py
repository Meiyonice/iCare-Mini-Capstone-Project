"""Export configuration, datasets and file rendering (PDF and Excel).

The rule this module keeps: an export is the screen it came from, in a file.
Every dataset is built from the same scope and filters the API uses, so a
personnel account cannot export another office's reports by editing a request,
and an anonymous reporter never appears in a columns list because no dataset
carries a reporter name at all.

Layout of the module:

    KINDS            what can be exported, and which columns each offers
    parse_config()   validates the request (period, limit, columns, filters)
    build()          produces a Dataset: headers, rows, totals, applied filters
    render_pdf()     branded A4 report, repeating header row, page numbers
    render_xlsx()    workbook with a styled summary sheet and a sortable table
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO

from django.db.models import Count, Q
from django.utils import timezone

from accounts.departments import label as department_label
from accounts.models import SystemSettings, User
from audit.models import AuditCategory, AuditLog
from reports import analytics
from reports.models import (
    CLOSED_REPORT_STATUSES,
    Category,
    Priority,
    Report,
    ReportDepartment,
    ReportStatus,
    ReportStatusHistory,
    ReportType,
    SenderRole,
)
from reports.permissions import scoped_reports

I_CARE = "iCare"
TAGLINE = "You Share, I Care"

# Purple palette, matching the application.
BRAND_900 = "#3F2168"
BRAND_700 = "#5C3598"
BRAND_500 = "#7C58B8"
LAV_200 = "#E2C8F9"
LAV_100 = "#EDDEFB"
INK = "#241436"
MUTED = "#6B5589"

LIMIT_CHOICES = (10, 25, 50, 100, 500)
MAX_ROWS = 50000


def _columns(*pairs):
    return [{"key": key, "label": label} for key, label in pairs]


KINDS = {
    "reports": {
        "label": "Report records",
        "description": (
            "One row per report: reference, tags, status, responsible office and "
            "the other offices on the case. Reporter identity is never included."
        ),
        "date_field": "created_at",
        "date_label": "Submitted",
        "roles": ("admin", "personnel"),
        "columns": _columns(
            ("reference", "Reference"),
            ("submitted", "Submitted"),
            ("title", "Title"),
            ("tags", "Tags"),
            ("report_type", "Report type"),
            ("status", "Status"),
            ("priority", "Priority"),
            ("office", "Responsible office"),
            ("offices", "Offices on the case"),
            ("staff_involved", "Staff involved"),
            ("last_activity", "Last activity"),
            ("resolved", "Resolved"),
        ),
        "default_columns": [
            "reference", "submitted", "title", "tags", "status",
            "priority", "office", "offices",
        ],
        "filters": (
            "status", "priority", "report_type", "staff_involved",
            "awaiting_reply", "overdue", "department", "category", "search",
        ),
    },
    "status-history": {
        "label": "Status history",
        "description": (
            "Every status change with the office that made it, so a case's "
            "progress can be reviewed as a timeline."
        ),
        "date_field": "created_at",
        "date_label": "Changed",
        "roles": ("admin", "personnel"),
        "columns": _columns(
            ("reference", "Reference"),
            ("changed_at", "Changed at"),
            ("from_status", "From"),
            ("to_status", "To"),
            ("changed_by", "Changed by"),
            ("office", "Responsible office"),
        ),
        "default_columns": [
            "reference", "changed_at", "from_status", "to_status", "changed_by",
        ],
        "filters": ("status", "department", "search"),
    },
    "audit": {
        "label": "Audit log",
        "description": (
            "Recorded actions across the system. Administrator only; IP addresses "
            "are excluded unless the column is explicitly selected."
        ),
        "date_field": "created_at",
        "date_label": "Recorded",
        "roles": ("admin",),
        "columns": _columns(
            ("created_at", "Recorded at"),
            ("actor", "Actor"),
            ("category", "Category"),
            ("action", "Action"),
            ("target", "Target"),
            ("detail", "Details"),
            ("ip_address", "IP address"),
        ),
        "default_columns": ["created_at", "actor", "category", "action", "target", "detail"],
        "filters": ("category", "search"),
    },
    "security": {
        "label": "Security log",
        "description": (
            "Sign-ins, failed attempts and security-sensitive actions. "
            "Administrator only; IP addresses are excluded unless the column "
            "is explicitly selected."
        ),
        "date_field": "created_at",
        "date_label": "Recorded",
        "roles": ("admin",),
        "columns": _columns(
            ("created_at", "Recorded at"),
            ("actor", "Actor"),
            ("action", "Action"),
            ("target", "Target"),
            ("detail", "Details"),
            ("ip_address", "IP address"),
        ),
        "default_columns": ["created_at", "actor", "action", "target", "detail"],
        "filters": ("search",),
    },
    "departments": {
        "label": "Department activity",
        "description": (
            "Each office with its personnel and the reports routed to it in the "
            "selected period, split into still open, resolved and closed, plus "
            "reports it is coordinating for another office."
        ),
        "date_field": "created_at",
        "date_label": "Submitted",
        "roles": ("admin",),
        "columns": _columns(
            ("office", "Office"),
            ("personnel", "Personnel"),
            ("total", "Reports received"),
            ("open", "Still open"),
            ("resolved", "Resolved"),
            ("closed", "Closed"),
            ("coordinating", "Coordinating elsewhere"),
        ),
        "default_columns": [
            "office", "personnel", "total", "open", "resolved", "closed", "coordinating",
        ],
        "filters": ("status",),
    },
    "dashboard": {
        "label": "Dashboard summary",
        "description": (
            "The dashboard as a document: totals, reports over time, and the "
            "status, priority and office breakdowns for the chosen period."
        ),
        "date_field": "created_at",
        "date_label": "Submitted",
        "roles": ("admin", "personnel"),
        "columns": _columns(
            ("metric", "Metric"),
            ("value", "Value"),
        ),
        "default_columns": ["metric", "value"],
        "filters": ("status", "priority", "department"),
    },
}


class ExportError(ValueError):
    """A configuration the backend refuses, with a message a person can act on."""


def kinds_for(user):
    role = getattr(user, "role", "")
    return [key for key, spec in KINDS.items() if role in spec["roles"]]


def options(user):
    """What the export dialog renders: only kinds and filters this role may use."""
    from accounts.departments import payload as department_payload

    available = kinds_for(user)
    return {
        "kinds": [
            {
                "key": key,
                "label": KINDS[key]["label"],
                "description": KINDS[key]["description"],
                "date_label": KINDS[key]["date_label"],
                "columns": KINDS[key]["columns"],
                "default_columns": KINDS[key]["default_columns"],
                "filters": list(KINDS[key]["filters"]),
            }
            for key in available
        ],
        "periods": [
            {"key": key, "label": label}
            for key, label in analytics.PERIOD_LABELS.items()
        ],
        "limits": list(LIMIT_CHOICES),
        "max_rows": MAX_ROWS,
        "departments": department_payload(),
        "statuses": [
            {"key": value, "label": label} for value, label in ReportStatus.choices
        ],
        "priorities": [
            {"key": value, "label": label} for value, label in Priority.choices
        ],
        "report_types": [
            {"key": value, "label": label} for value, label in ReportType.choices
        ],
        "report_categories": [
            {"key": category.slug, "label": category.name}
            for category in Category.objects.filter(is_active=True).order_by("name")
        ],
        "audit_categories": [
            {"key": value, "label": label}
            for value, label in AuditLog._meta.get_field("category").choices
        ],
        "defaults": {"period": "this_month", "limit": 100, "order": "newest"},
        "notice": (
            "Exports respect your access: only the reports your office may read are "
            "included, and anonymous reporters are never identified."
        ),
    }


def _as_bool(value):
    return str(value).lower() in {"1", "true", "yes", "on"}


def parse_config(params, user, *, require_kind=True):
    """Validate an export request. Every failure here becomes a 400, not a guess."""
    kind = (params.get("kind") or "").strip()
    if require_kind and kind not in KINDS:
        raise ExportError("Choose one of the available data sets to export.")
    if kind and kind not in kinds_for(user):
        raise ExportError("Your role cannot export this data set.")
    if not kind:
        kind = kinds_for(user)[0] if kinds_for(user) else ""
        if not kind:
            raise ExportError("Your role cannot export any data set.")

    spec = KINDS[kind]
    period = (params.get("period") or "this_month").strip()
    try:
        start, end, range_label = analytics.resolve_period(
            period, params.get("date_from"), params.get("date_to")
        )
    except ValueError as exc:
        # A bad period or date pair is a request problem, not a server fault.
        raise ExportError(str(exc)) from exc

    raw_limit = (str(params.get("limit", "100")) or "100").strip().lower()
    if raw_limit in {"all", "0", ""}:
        limit = None
    else:
        try:
            limit = int(raw_limit)
        except ValueError as exc:
            raise ExportError("The record count must be a number or 'all'.") from exc
        if limit < 1:
            raise ExportError("Choose at least one record.")
        if limit > MAX_ROWS:
            raise ExportError(
                f"Export at most {MAX_ROWS:,} records at a time, or choose 'All' "
                "and narrow the period."
            )

    order = (params.get("order") or "newest").strip()
    if order not in {"newest", "oldest"}:
        raise ExportError("Choose whether records run newest or oldest first.")

    requested = _list_param(params, "columns")
    allowed = {column["key"] for column in spec["columns"]}
    if requested:
        unknown = [item for item in requested if item not in allowed]
        if unknown:
            raise ExportError(f"Unknown column: {unknown[0]}.")
        columns = requested
    else:
        columns = list(spec["default_columns"])

    filters = {}
    for key in spec["filters"]:
        value = (params.get(key) or "").strip()
        if value:
            filters[key] = value

    # An IP address is a sensitive field even for an administrator, so it is
    # only included when asked for explicitly and never as a default.
    if kind in {"audit", "security"} and "ip_address" in columns and getattr(user, "role", "") != "admin":
        raise ExportError("Only an administrator can include IP addresses.")

    return {
        "kind": kind,
        "spec": spec,
        # NB: not `format` — DRF reserves that query parameter for content
        # negotiation and would answer 404 before this view ran.
        "format": (params.get("file_format") or "pdf").strip().lower(),
        "period": period,
        "start": start,
        "end": end,
        "range_label": range_label,
        "date_label": spec["date_label"],
        "limit": limit,
        "order": order,
        "columns": columns,
        "filters": filters,
    }


def _list_param(params, name):
    if hasattr(params, "getlist"):
        values = params.getlist(name)
    else:
        values = params.get(name) or []
    if isinstance(values, str):
        values = [item for item in values.split(",")]
    return [item.strip() for item in values if item and item.strip()]


def human_filters(config):
    """A one-line description of what the file contains."""
    parts = []
    filters = config["filters"]
    if filters.get("department"):
        parts.append(f"Office: {department_label(filters['department'])}")
    if filters.get("status"):
        labels = dict(ReportStatus.choices)
        parts.append(
            "Status: " + ", ".join(labels.get(item.strip(), item) for item in filters["status"].split(","))
        )
    if filters.get("priority"):
        labels = dict(Priority.choices)
        parts.append(
            "Priority: "
            + ", ".join(
                labels.get(item.strip(), item)
                for item in filters["priority"].split(",")
            )
        )
    if filters.get("report_type"):
        parts.append(
            f"Type: {dict(ReportType.choices).get(filters['report_type'], filters['report_type'])}"
        )
    if filters.get("staff_involved"):
        parts.append("Staff involved only")
    if filters.get("awaiting_reply"):
        parts.append("Awaiting a staff reply")
    if filters.get("overdue"):
        parts.append(
            "Overdue for first reply"
            if filters["overdue"] == "response"
            else "Overdue for follow-up"
        )
    if filters.get("category"):
        parts.append(f"Category: {filters['category']}")
    if filters.get("search"):
        parts.append(f'Search: "{filters["search"]}"')
    if not parts:
        parts.append("No further filters")
    return " · ".join(parts)


class Dataset:
    """Headers, rows and the counts a document header needs."""

    def __init__(self, config, headers, rows, total, *, extra=None, notes=None):
        self.config = config
        self.headers = headers
        self.rows = rows
        self.total = total
        self.extra = extra or {}
        self.notes = notes or []

    @property
    def exported(self):
        return len(self.rows)


def build(config, user):
    builders = {
        "reports": _reports_dataset,
        "status-history": _history_dataset,
        "audit": _audit_dataset,
        "security": _security_dataset,
        "departments": _departments_dataset,
        "dashboard": _dashboard_dataset,
    }
    return builders[config["kind"]](config, user)


def _apply_order(queryset, config, field="created_at"):
    if config["order"] == "oldest":
        return queryset.order_by(field, "id")
    return queryset.order_by(f"-{field}", "-id")


def _limited(queryset, config):
    if config["limit"] is not None:
        return queryset[: config["limit"]]
    return queryset


def _report_queryset(config, user):
    queryset = scoped_reports(user).distinct()
    queryset = analytics.in_range(queryset, "created_at", config["start"], config["end"])

    filters = config["filters"]
    if filters.get("status"):
        queryset = queryset.filter(
            status__in=[item.strip() for item in filters["status"].split(",") if item.strip()]
        )
    if filters.get("priority"):
        queryset = queryset.filter(
            priority__in=[item.strip() for item in filters["priority"].split(",") if item.strip()]
        )
    if filters.get("report_type"):
        queryset = queryset.filter(report_type=filters["report_type"])
    if filters.get("department"):
        queryset = queryset.filter(owning_department=filters["department"])
    if filters.get("category"):
        value = filters["category"]
        if str(value).isdigit():
            queryset = queryset.filter(categories__id=int(value))
        else:
            queryset = queryset.filter(categories__slug=value)
        queryset = queryset.distinct()
    if filters.get("staff_involved") and _as_bool(filters["staff_involved"]):
        queryset = queryset.filter(staff_involved=True)
    if filters.get("awaiting_reply") and _as_bool(filters["awaiting_reply"]):
        queryset = queryset.filter(
            messages__sender_role=SenderRole.STUDENT,
            messages__read_by_staff_at__isnull=True,
        ).distinct()
    overdue = filters.get("overdue")
    if overdue in {"response", "followup"}:
        settings_obj = SystemSettings.load()
        if overdue == "response":
            cutoff = timezone.now() - timedelta(
                hours=settings_obj.acknowledge_within_hours
            )
            queryset = queryset.exclude(status__in=CLOSED_REPORT_STATUSES).filter(
                status=ReportStatus.SUBMITTED, created_at__lt=cutoff
            )
        else:
            cutoff = timezone.now() - timedelta(
                hours=settings_obj.followup_within_hours
            )
            queryset = queryset.exclude(status__in=CLOSED_REPORT_STATUSES).filter(
                last_activity_at__lt=cutoff
            )
    if filters.get("search"):
        term = filters["search"]
        condition = Q(title__icontains=term) | Q(description__icontains=term)
        digits = term.lstrip("#")
        if digits.isdigit():
            condition |= Q(report_number=int(digits))
        queryset = queryset.filter(condition)
    return queryset


def _reports_dataset(config, user):
    queryset = _report_queryset(config, user)
    total = queryset.count()
    # Prefetch before slicing: filters cannot follow a slice, and one query for
    # tags and offices keeps a large export from issuing a query per row.
    rows_source = queryset.prefetch_related("categories", "involvements")
    rows_source = _limited(_apply_order(rows_source, config), config)

    def value(report, key):
        if key == "reference":
            return report.reference
        if key == "submitted":
            return _local(report.created_at)
        if key == "last_activity":
            return _local(report.last_activity_at)
        if key == "resolved":
            return _local(report.resolved_at)
        if key == "title":
            return report.title
        if key == "tags":
            return ", ".join(sorted(category.name for category in report.categories.all()))
        if key == "report_type":
            return report.get_report_type_display()
        if key == "status":
            return report.get_status_display()
        if key == "priority":
            return report.get_priority_display()
        if key == "office":
            return report.owning_department_label
        if key == "offices":
            return ", ".join(
                sorted(
                    row.department_label
                    for row in report.involvements.all()
                    if row.status == "active"
                )
            )
        if key == "staff_involved":
            return "Yes" if report.staff_involved else "No"
        return ""

    rows = [[value(report, key) for key in config["columns"]] for report in rows_source]
    headers = [column for column in KINDS["reports"]["columns"] if column["key"] in config["columns"]]
    notes = [
        "Reporter identity and report conversations are excluded from this export.",
    ]
    return Dataset(config, headers, rows, total, notes=notes)


def _history_dataset(config, user):
    queryset = ReportStatusHistory.objects.filter(report__in=scoped_reports(user))
    queryset = analytics.in_range(queryset, "created_at", config["start"], config["end"])
    filters = config["filters"]
    if filters.get("department"):
        queryset = queryset.filter(report__owning_department=filters["department"])
    if filters.get("status"):
        queryset = queryset.filter(
            to_status__in=[item.strip() for item in filters["status"].split(",") if item.strip()]
        )
    if filters.get("search"):
        term = filters["search"]
        condition = Q(report__title__icontains=term)
        digits = term.lstrip("#")
        if digits.isdigit():
            condition |= Q(report__report_number=int(digits))
        queryset = queryset.filter(condition)

    total = queryset.count()
    queryset = _limited(_apply_order(queryset, config), config).select_related("report")

    def value(entry, key):
        if key == "reference":
            return entry.report.reference
        if key == "changed_at":
            return _local(entry.created_at)
        if key == "from_status":
            return dict(ReportStatus.choices).get(entry.from_status, entry.from_status or "—")
        if key == "to_status":
            return dict(ReportStatus.choices).get(entry.to_status, entry.to_status)
        if key == "changed_by":
            return entry.changed_by_name or "System"
        if key == "office":
            return entry.report.owning_department_label
        return ""

    rows = [[value(entry, key) for key in config["columns"]] for entry in queryset]
    headers = [c for c in KINDS["status-history"]["columns"] if c["key"] in config["columns"]]
    return Dataset(config, headers, rows, total,
                   notes=["Internal notes attached to a status change are not exported."])


def _audit_dataset(config, user):
    if getattr(user, "role", "") != "admin":
        raise ExportError("Only an administrator can export the audit log.")
    queryset = AuditLog.objects.all()
    queryset = analytics.in_range(queryset, "created_at", config["start"], config["end"])
    filters = config["filters"]
    if filters.get("category"):
        queryset = queryset.filter(category=filters["category"])
    if filters.get("search"):
        term = filters["search"]
        queryset = queryset.filter(
            Q(action__icontains=term)
            | Q(actor_name__icontains=term)
            | Q(target_type__icontains=term)
        )

    total = queryset.count()
    queryset = _limited(_apply_order(queryset, config), config)

    def value(entry, key):
        if key == "created_at":
            return _local(entry.created_at)
        if key == "actor":
            return entry.actor_name or "System"
        if key == "category":
            return entry.get_category_display()
        if key == "action":
            return entry.action
        if key == "target":
            return f"{entry.target_type} {entry.target_id}".strip()
        if key == "detail":
            return _flatten(entry.metadata)
        if key == "ip_address":
            return entry.ip_address or ""
        return ""

    rows = [[value(entry, key) for key in config["columns"]] for entry in queryset]
    headers = [c for c in KINDS["audit"]["columns"] if c["key"] in config["columns"]]
    return Dataset(
        config,
        headers,
        rows,
        total,
        notes=[
            "Audit entries are append-only. IP addresses are omitted unless selected.",
        ],
    )


def _security_dataset(config, user):
    """The security slice of the audit trail, exported like the Audit Log."""
    if getattr(user, "role", "") != "admin":
        raise ExportError("Only an administrator can export the security log.")
    queryset = AuditLog.objects.filter(category=AuditCategory.SECURITY)
    queryset = analytics.in_range(queryset, "created_at", config["start"], config["end"])
    if config["filters"].get("search"):
        term = config["filters"]["search"]
        queryset = queryset.filter(
            Q(action__icontains=term)
            | Q(actor_name__icontains=term)
            | Q(target_type__icontains=term)
            | Q(target_id__icontains=term)
            | Q(ip_address__icontains=term)
        )

    total = queryset.count()
    queryset = _limited(_apply_order(queryset, config), config)

    def value(entry, key):
        if key == "created_at":
            return _local(entry.created_at)
        if key == "actor":
            return entry.actor_name or "System"
        if key == "action":
            return entry.action
        if key == "target":
            return f"{entry.target_type} {entry.target_id}".strip()
        if key == "detail":
            return _flatten(entry.metadata)
        if key == "ip_address":
            return entry.ip_address or ""
        return ""

    rows = [[value(entry, key) for key in config["columns"]] for entry in queryset]
    headers = [c for c in KINDS["security"]["columns"] if c["key"] in config["columns"]]
    return Dataset(
        config,
        headers,
        rows,
        total,
        notes=[
            "Security events only. Passwords, tokens and session identifiers are "
            "never stored in the trail, so they cannot appear here.",
        ],
    )


def _departments_dataset(config, user):
    if getattr(user, "role", "") != "admin":
        raise ExportError("Only an administrator can export department activity.")

    in_period = analytics.in_range(
        Report.objects.all(), "created_at", config["start"], config["end"]
    )
    if config["filters"].get("status"):
        in_period = in_period.filter(
            status__in=[
                item.strip()
                for item in config["filters"]["status"].split(",")
                if item.strip()
            ]
        )

    from accounts.departments import payload as department_payload

    rows = []
    for office in department_payload():
        code = office["code"]
        office_reports = in_period.filter(owning_department=code)
        rows.append(
            {
                "office": office["name"],
                "personnel": User.objects.filter(
                    role="personnel", department=code, deleted_at__isnull=True
                ).count(),
                "open": office_reports.exclude(status__in=["resolved", "closed"]).count(),
                "resolved": office_reports.filter(status="resolved").count(),
                "closed": office_reports.filter(status="closed").count(),
                "coordinating": ReportDepartment.objects.filter(
                    department=code,
                    status="active",
                    role="coordinating",
                    report__in=in_period,
                ).count(),
                "total": office_reports.count(),
            }
        )
    rows.sort(key=lambda row: row["office"])

    total = len(rows)
    if config["order"] == "oldest":
        rows = list(reversed(rows))
    if config["limit"] is not None:
        rows = rows[: config["limit"]]

    mapped = [[row[key] for key in config["columns"]] for row in rows]
    headers = [c for c in KINDS["departments"]["columns"] if c["key"] in config["columns"]]
    return Dataset(
        config,
        headers,
        mapped,
        total,
        notes=[
            "Report counts cover the selected period; personnel counts current accounts.",
            "Coordinating elsewhere means another office owns the report and this one joined it.",
        ],
    )


def _dashboard_dataset(config, user):
    reports = _report_queryset(config, user)
    points = analytics.trend(reports, config["start"], config["end"])
    summary = analytics.series_summary(points)

    statuses = list(reports.values("status").annotate(count=Count("id")).order_by("-count"))
    status_labels = dict(ReportStatus.choices)
    priorities = list(reports.values("priority").annotate(count=Count("id")).order_by("-count"))
    departments = list(
        reports.values("owning_department").annotate(count=Count("id")).order_by("-count")
    )

    metrics = [
        ["Total reports", summary["total"]],
        ["Reports per day (average)", _average(points)],
        ["Busiest day", f'{summary["peak"]["date"]} ({summary["peak"]["count"]})' if summary["peak"] else "—"],
        ["First half of period", summary["earlier"]],
        ["Second half of period", summary["later"]],
        ["Change between halves", "—" if summary["change_percent"] is None else f'{summary["change_percent"]}%'],
    ]
    for row in statuses:
        metrics.append([f"Status · {status_labels.get(row['status'], row['status'])}", row["count"]])
    for row in priorities:
        metrics.append([f"Priority · {row['priority'].title()}", row["count"]])
    for row in departments:
        metrics.append(
            [f"Office · {department_label(row['owning_department'])}", row["count"]]
        )

    total = summary["total"]
    rows = metrics[: config["limit"]] if config["limit"] else metrics
    headers = [{"key": "metric", "label": "Metric"}, {"key": "value", "label": "Value"}]
    return Dataset(
        config,
        headers,
        rows,
        total,
        extra={
            "trend": points,
            "summary": summary,
            "statuses": [
                {"label": status_labels.get(row["status"], row["status"]), "count": row["count"]}
                for row in statuses
            ],
            "priorities": [
                {"label": row["priority"].title(), "count": row["count"]} for row in priorities
            ],
            "departments": [
                {"label": department_label(row["owning_department"]), "count": row["count"]}
                for row in departments
            ],
        },
        notes=["A report is counted on the day it was submitted, in the school's time zone."],
    )


def _average(points):
    if not points:
        return 0
    return round(sum(point["count"] for point in points) / len(points), 2)


def _flatten(metadata):
    if not metadata:
        return ""
    parts = []
    for key, value in sorted(metadata.items()):
        if isinstance(value, (dict, list)):
            value = str(value)
        parts.append(f"{key}={value}")
    return " · ".join(parts)


def _local(value):
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return timezone.localtime(value)
    return value


# --------------------------------------------------------------------------- PDF

def render_pdf(dataset):
    """A4 document: brand band, summary, chart (dashboard) and a paged table."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.graphics.shapes import Drawing, Line, PolyLine, String
    from reportlab.platypus import (
        BaseDocTemplate,
        Frame,
        PageTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )

    config = dataset.config
    buffer = BytesIO()
    page_width, page_height = A4
    margin = 16 * mm

    brand = colors.HexColor(BRAND_700)
    deep = colors.HexColor(BRAND_900)
    lav = colors.HexColor(LAV_200)
    pale = colors.HexColor(LAV_100)
    ink = colors.HexColor(INK)
    muted = colors.HexColor(MUTED)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ICareTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=16, leading=19, textColor=deep, spaceAfter=2,
    )
    meta_style = ParagraphStyle(
        "ICareMeta", parent=styles["Normal"], fontName="Helvetica",
        fontSize=8.4, leading=11.4, textColor=muted,
    )
    section_style = ParagraphStyle(
        "ICareSection", parent=styles["Heading2"], fontName="Helvetica-Bold",
        fontSize=10.5, leading=13, textColor=brand, spaceBefore=8, spaceAfter=4,
    )
    cell_style = ParagraphStyle(
        "ICareCell", parent=styles["Normal"], fontName="Helvetica",
        fontSize=7.6, leading=9.6, textColor=ink,
    )
    head_style = ParagraphStyle(
        "ICareHead", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=7.6, leading=9.6, textColor=colors.white,
    )

    story = []
    story.append(Paragraph(f'{I_CARE} · {config["spec"]["label"]}', title_style))
    exported_line = (
        f'{dataset.exported:,} of {dataset.total:,} matching records'
        if dataset.exported != dataset.total
        else f"{dataset.total:,} records"
    )
    story.append(
        Paragraph(
            f'{config["range_label"]} · {human_filters(config)}<br/>'
            f"Generated {timezone.localtime():%d %b %Y, %H:%M} · {exported_line} · "
            f'{"Oldest first" if config["order"] == "oldest" else "Newest first"}',
            meta_style,
        )
    )
    story.append(Spacer(1, 6))

    if dataset.notes:
        story.append(Paragraph(" ".join(dataset.notes), meta_style))
        story.append(Spacer(1, 4))

    if dataset.extra.get("trend"):
        story.append(Paragraph("Reports over time", section_style))
        story.append(_chart(dataset.extra["trend"], page_width - 2 * margin))
        story.append(Spacer(1, 6))

        breakdown = []
        for group, label in (
            (dataset.extra.get("statuses"), "By status"),
            (dataset.extra.get("priorities"), "By priority"),
            (dataset.extra.get("departments"), "By office"),
        ):
            if not group:
                continue
            breakdown.append(
                [Paragraph(f"<b>{label}</b>", cell_style)]
                + [Paragraph(entry["label"], cell_style) for entry in group[:6]]
            )
            breakdown.append(
                [Paragraph("", cell_style)]
                + [Paragraph(str(entry["count"]), cell_style) for entry in group[:6]]
            )
        if breakdown:
            story.append(Paragraph("Breakdown", section_style))
            table = Table(breakdown, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), pale),
                        ("BOX", (0, 0), (-1, -1), 0.4, lav),
                        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.white),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 6))

    story.append(Paragraph("Records", section_style))

    if not dataset.rows:
        story.append(Paragraph("No records match these filters.", meta_style))
    else:
        header = [Paragraph(column["label"], head_style) for column in dataset.headers]
        body = [
            [_pdf_cell(value, cell_style) for value in row] for row in dataset.rows
        ]
        widths = _column_widths(dataset.headers, page_width - 2 * margin)
        table = Table([header] + body, colWidths=widths, repeatRows=1, hAlign="LEFT")
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), brand),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.3, lav),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
        for index in range(1, len(body) + 1):
            if index % 2 == 0:
                style.append(("BACKGROUND", (0, index), (-1, index), pale))
        table.setStyle(TableStyle(style))
        story.append(table)

    def decorate(canvas, doc):
        canvas.saveState()
        # Brand band across the top of every page.
        canvas.setFillColor(deep)
        canvas.rect(0, page_height - 22 * mm, page_width, 22 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(margin, page_height - 13 * mm, I_CARE)
        canvas.setFont("Helvetica", 7.6)
        canvas.setFillColor(lav)
        canvas.drawString(margin, page_height - 17.6 * mm, TAGLINE)
        canvas.drawRightString(
            page_width - margin,
            page_height - 13 * mm,
            f'{config["spec"]["label"]} · {config["range_label"]}',
        )
        canvas.drawRightString(
            page_width - margin,
            page_height - 17.6 * mm,
            "School concern reporting",
        )
        # Footer: page numbers and the access reminder.
        canvas.setFillColor(muted)
        canvas.setFont("Helvetica", 7.4)
        canvas.drawString(margin, 10 * mm, "Confidential — for authorised school personnel only.")
        canvas.drawRightString(
            page_width - margin, 10 * mm, f"Page {doc.page}"
        )
        canvas.setStrokeColor(lav)
        canvas.setLineWidth(0.5)
        canvas.line(margin, 13.5 * mm, page_width - margin, 13.5 * mm)
        canvas.restoreState()

    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=28 * mm,
        bottomMargin=18 * mm,
        title=f"{I_CARE} {config['spec']['label']}",
        author=I_CARE,
        subject=f'{config["range_label"]} · {human_filters(config)}',
        creator=I_CARE,
    )
    frame = Frame(
        doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body",
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
    )
    doc.addPageTemplates([PageTemplate(id="icare", frames=[frame], onPage=decorate)])
    doc.build(story)
    return buffer.getvalue()


def _pdf_cell(value, style):
    from reportlab.platypus import Paragraph

    if isinstance(value, datetime):
        text = timezone.localtime(value).strftime("%d %b %Y, %H:%M")
    elif isinstance(value, date):
        text = value.strftime("%d %b %Y")
    elif value is None:
        text = "—"
    else:
        text = str(value)
    # Paragraph markup uses < > &, so a title containing them must be escaped.
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return Paragraph(text or "—", style)


def _column_widths(headers, available):
    weights = {
        "title": 2.4, "tags": 1.5, "offices": 1.6, "detail": 2.4, "action": 1.4,
        "reference": 0.9, "submitted": 1.2, "changed_at": 1.2, "created_at": 1.2,
        "status": 1.0, "priority": 0.9, "office": 1.5, "changed_by": 1.2,
        "report_type": 1.1, "staff_involved": 0.9, "last_activity": 1.2,
        "resolved": 1.2, "from_status": 1.0, "to_status": 1.0, "actor": 1.1,
        "category": 1.0, "target": 1.4, "ip_address": 1.1, "personnel": 0.7,
        "open": 0.6, "coordinating": 0.9, "total": 0.7, "metric": 2.4, "value": 1.0,
    }
    weights_list = [weights.get(column["key"], 1.0) for column in headers]
    total = sum(weights_list)
    return [available * weight / total for weight in weights_list]


def _chart(points, available_width):
    """A small line chart drawn with reportlab primitives (no extra dependency)."""
    from reportlab.lib import colors
    from reportlab.graphics.shapes import Drawing, Line, PolyLine, String

    height = 130
    drawing = Drawing(available_width, height)
    pad_left, pad_right, pad_top, pad_bottom = 26, 8, 12, 20
    plot_width = available_width - pad_left - pad_right
    plot_height = height - pad_top - pad_bottom

    counts = [point["count"] for point in points]
    peak = max(counts) if counts else 1
    peak = max(peak, 1)

    drawing.add(
        Line(
            pad_left, pad_bottom, pad_left + plot_width, pad_bottom,
            strokeColor=colors.HexColor(LAV_200), strokeWidth=0.8,
        )
    )
    drawing.add(
        Line(
            pad_left, pad_bottom, pad_left, pad_bottom + plot_height,
            strokeColor=colors.HexColor(LAV_200), strokeWidth=0.8,
        )
    )

    step = plot_width / max(len(points) - 1, 1)
    coordinates = []
    for index, point in enumerate(points):
        x = pad_left + index * step
        y = pad_bottom + (point["count"] / peak) * plot_height
        coordinates.extend([x, y])

    if len(coordinates) >= 4:
        drawing.add(
            PolyLine(
                coordinates,
                strokeColor=colors.HexColor(BRAND_700),
                strokeWidth=1.4,
                strokeLineJoin=1,
            )
        )
        # Dots only when the series is short enough to stay readable.
        if len(points) <= 60:
            from reportlab.graphics.shapes import Circle

            for index in range(0, len(coordinates), 2):
                drawing.add(
                    Circle(
                        coordinates[index], coordinates[index + 1], 1.5,
                        fillColor=colors.HexColor(BRAND_700), strokeColor=None,
                    )
                )

    drawing.add(
        String(
            pad_left - 4, pad_bottom + plot_height / 2, str(peak),
            fontName="Helvetica", fontSize=6.5, textAnchor="end",
            fillColor=colors.HexColor(MUTED),
        )
    )
    if points:
        drawing.add(
            String(
                pad_left, pad_bottom - 10, points[0]["date"],
                fontName="Helvetica", fontSize=6.5,
                fillColor=colors.HexColor(MUTED),
            )
        )
        drawing.add(
            String(
                pad_left + plot_width, pad_bottom - 10, points[-1]["date"],
                fontName="Helvetica", fontSize=6.5, textAnchor="end",
                fillColor=colors.HexColor(MUTED),
            )
        )
    return drawing


# -------------------------------------------------------------------------- XLSX

def render_xlsx(dataset):
    """Summary sheet plus a filterable data sheet, styled with the brand palette."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.properties import PageSetupProperties

    config = dataset.config
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"

    brand = PatternFill("solid", fgColor="FF5C3598")
    deep = PatternFill("solid", fgColor="FF3F2168")
    pale = PatternFill("solid", fgColor="FFEDDEFB")
    thin = Side(style="thin", color="FFD5B8F1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    summary.merge_cells("A1:D1")
    title = summary["A1"]
    title.value = f"{I_CARE} · {config['spec']['label']}"
    title.font = Font(name="Calibri", size=16, bold=True, color="FFFFFFFF")
    title.fill = deep
    title.alignment = Alignment(vertical="center", indent=1)
    summary.row_dimensions[1].height = 30

    summary.merge_cells("A2:D2")
    subtitle = summary["A2"]
    subtitle.value = f"{TAGLINE} — school concern reporting"
    subtitle.font = Font(name="Calibri", size=10, color="FFFFFFFF")
    subtitle.fill = brand
    subtitle.alignment = Alignment(vertical="center", indent=1)
    summary.row_dimensions[2].height = 20

    meta = [
        ("Date range", f'{config["range_label"]} ({config["date_label"].lower()} dates)'),
        ("Filters", human_filters(config)),
        ("Order", "Oldest first" if config["order"] == "oldest" else "Newest first"),
        ("Matching records", dataset.total),
        ("Exported records", dataset.exported),
        ("Limited by record count", "Yes" if dataset.exported != dataset.total else "No"),
        ("Generated", timezone.localtime().strftime("%d %b %Y, %H:%M")),
    ]
    row = 4
    for label, value in meta:
        summary.cell(row=row, column=1, value=label).font = Font(bold=True, color="FF3F2168")
        cell = summary.cell(row=row, column=2, value=value)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        summary.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
        row += 1

    if dataset.notes:
        row += 1
        for note in dataset.notes:
            cell = summary.cell(row=row, column=1, value=note)
            cell.font = Font(size=9, italic=True, color="FF6B5589")
            # Notes are full sentences; without wrapping they run across the
            # merged range and into the neighbouring columns.
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            summary.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
            summary.row_dimensions[row].height = max(15, 14 * (len(note) // 90 + 1))
            row += 1

    if dataset.extra.get("trend"):
        row += 1
        summary.cell(row=row, column=1, value="Reports over time").font = Font(
            bold=True, size=12, color="FF3F2168"
        )
        row += 1
        for label, value in (
            ("Total", dataset.extra["summary"]["total"]),
            ("Average per day", _average(dataset.extra["trend"])),
        ):
            summary.cell(row=row, column=1, value=label)
            summary.cell(row=row, column=2, value=value)
            row += 1
        row += 1
        head = summary.cell(row=row, column=1, value="Date")
        head.fill = pale
        head.font = Font(bold=True)
        head2 = summary.cell(row=row, column=2, value="Reports")
        head2.fill = pale
        head2.font = Font(bold=True)
        row += 1
        for point in dataset.extra["trend"]:
            summary.cell(row=row, column=1, value=point["date"])
            summary.cell(row=row, column=2, value=point["count"])
            row += 1

    summary.column_dimensions["A"].width = 34
    for letter in ("B", "C", "D"):
        summary.column_dimensions[letter].width = 24

    # Print the summary on one page wide, content starting at the left margin.
    summary.print_options.horizontalCentered = False
    summary.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    summary.page_setup.fitToWidth = 1
    summary.page_setup.fitToHeight = 0

    data_sheet = workbook.create_sheet("Data")
    data_sheet.append([column["label"] for column in dataset.headers])
    for cell in data_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFFFF")
        cell.fill = brand
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = border
    data_sheet.row_dimensions[1].height = 22

    for row_values in dataset.rows:
        data_sheet.append([_xlsx_value(value) for value in row_values])

    for index, column in enumerate(dataset.headers, start=1):
        letter = get_column_letter(index)
        width = 14
        if column["key"] in {"title", "detail", "metric"}:
            width = 42
        elif column["key"] in {"tags", "offices", "office", "target"}:
            width = 30
        elif column["key"] in {"submitted", "changed_at", "created_at", "last_activity", "resolved"}:
            width = 20
        data_sheet.column_dimensions[letter].width = width
        for cell in data_sheet[letter][1:]:
            if isinstance(cell.value, datetime):
                cell.number_format = "dd mmm yyyy hh:mm"
            cell.alignment = Alignment(vertical="top", wrap_text=width >= 30)
            cell.border = border

    data_sheet.freeze_panes = "A2"
    if dataset.rows:
        data_sheet.auto_filter.ref = (
            f"A1:{get_column_letter(len(dataset.headers))}{len(dataset.rows) + 1}"
        )

    # A wide export is easier to read on paper with a repeating header row and
    # every column fitted to one page width; the content still starts left.
    data_sheet.print_title_rows = "1:1"
    data_sheet.page_setup.orientation = "landscape"
    data_sheet.page_setup.paperSize = data_sheet.PAPERSIZE_A4
    data_sheet.print_options.horizontalCentered = False
    data_sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    data_sheet.page_setup.fitToWidth = 1
    data_sheet.page_setup.fitToHeight = 0

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _xlsx_value(value):
    """Keep dates as dates, numbers as numbers, and text from becoming formulas."""
    if isinstance(value, datetime):
        return timezone.localtime(value).replace(tzinfo=None)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, str):
        # A title such as "=SUM(A1)" must stay text in a spreadsheet.
        if value[:1] in {"=", "+", "-", "@"}:
            return "'" + value
        return value
    return value


def filename_for(dataset, extension):
    config = dataset.config
    parts = ["icare", config["kind"]]
    if config["start"]:
        parts.append(config["start"].isoformat())
    parts.append(config["end"].isoformat() if config["end"] else "all")
    return "-".join(parts) + f".{extension}"
