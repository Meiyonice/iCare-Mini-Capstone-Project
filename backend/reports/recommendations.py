"""Staff assignment recommendations.

The system only *recommends*. A coordinator reviews the list and approves the
final assignee; nothing here writes to a report. Recommendations are ordered by
a small, explainable score so the coordinator can see why someone was suggested.
"""

from datetime import datetime, timedelta, timezone as dt_timezone

from django.db.models import Count, Max, Q
from django.utils import timezone

from accounts.models import Role, STAFF_ROLES, SystemSettings, User
from reports.models import ReportStatus

OPEN_STATUSES = [
    ReportStatus.SUBMITTED,
    ReportStatus.UNDER_REVIEW,
    ReportStatus.IN_PROGRESS,
    ReportStatus.AWAITING_INFO,
]


def recommend_assignees(report, limit=None):
    """Return up to ``limit`` eligible staff with a score and human reasons."""
    settings_obj = SystemSettings.load()
    limit = limit or settings_obj.recommendation_count
    now = timezone.now()

    involved = report.involved_staff.values_list("pk", flat=True)
    queryset = (
        User.objects.filter(
            role__in=STAFF_ROLES,
            is_active=True,
            deleted_at__isnull=True,
        )
        .exclude(pk__in=involved)
        .annotate(
            open_cases=Count(
                "reports_assigned",
                filter=Q(reports_assigned__status__in=OPEN_STATUSES),
            ),
            recent_cases=Count(
                "reports_assigned",
                filter=Q(reports_assigned__assigned_at__gte=now - timedelta(days=7)),
            ),
            last_assigned_at=Max("reports_assigned__assigned_at"),
        )
    )

    department = (report.category.default_department or "").strip().lower()
    results = []
    for person in queryset:
        score = 0.0
        reasons = []

        if department and (person.department or "").strip().lower() == department:
            score += 3
            reasons.append(f"{person.department} department match")
        elif department:
            reasons.append("Different department")

        if person.is_available:
            score += 1
            reasons.append("Available")
        else:
            score -= 2
            reasons.append("Marked unavailable")

        # Workload: fewer open cases ranks higher, but never below availability.
        score -= min(person.open_cases, 12) * 0.5
        score -= min(person.recent_cases, 6) * 0.3
        reasons.append(
            f"{person.open_cases} open case{'s' if person.open_cases != 1 else ''}"
        )

        if person.role == Role.COORDINATOR:
            reasons.append("Coordinator")

        results.append(
            {
                "id": person.pk,
                "username": person.username,
                "full_name": person.display_name,
                "role": person.role,
                "role_label": person.get_role_display(),
                "department": person.department,
                "position": person.position,
                "open_cases": person.open_cases,
                "recent_cases": person.recent_cases,
                "is_available": person.is_available,
                "last_assigned_at": person.last_assigned_at,
                "score": round(score, 2),
                "reasons": reasons,
            }
        )

    # Highest score first, then the least busy, then the longest since the last
    # assignment (FIFO as a secondary factor only).
    results.sort(
        key=lambda item: (
            -item["score"],
            item["open_cases"],
            item["last_assigned_at"] or datetime.min.replace(tzinfo=dt_timezone.utc),
        )
    )
    return results[:limit]
