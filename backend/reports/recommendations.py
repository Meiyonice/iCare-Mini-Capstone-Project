"""Assignment recommendations.

Recommendations are advice, never an action: nothing here assigns, claims,
transfers or notifies. A person is only ever *suggested*.

Scoring follows the configurable weights in ``SystemSettings`` (expertise 35 %,
workload 30 %, department 20 %, availability 15 % by default) and is normalized
to 0–100 so the number means the same thing after an administrator retunes it.

Three things are hard filters, not scores, because they are policy rather than
preference:

* a report exclusion (the person is named in the concern),
* an inactive, deleted or grace-expired account,
* a role that may not claim reports.

When there is no data for a factor the explanation says so instead of inventing
a qualification — a suggestion that cannot be justified is worse than none.
"""

from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import STAFF_ROLES, SystemSettings, User
from accounts.permissions import has_permission, role_codenames
from reports.models import Report, ReportStatus
from reports.permissions import OPEN_STATUSES, eligible_claimers


def _weights(settings_obj):
    defaults = {"expertise": 35, "workload": 30, "department": 20, "availability": 15}
    stored = settings_obj.recommendation_weights or {}
    merged = {}
    for key, fallback in defaults.items():
        try:
            merged[key] = max(0, min(100, int(stored.get(key, fallback))))
        except (TypeError, ValueError):
            merged[key] = fallback
    total = sum(merged.values())
    if total <= 0:
        return defaults
    # Normalize so a partially configured set still totals 100 %.
    return {key: value * 100.0 / total for key, value in merged.items()}


def _workload_ceiling(queryset):
    """Highest open-case count among eligible people, used to scale the factor."""
    counts = [
        person.open_cases for person in queryset
    ]
    return max(counts) if counts else 0


def _base_queryset(report=None, exclude_user=None):
    claim_roles = [role for role in STAFF_ROLES if "reports.claim" in role_codenames(role)]
    queryset = (
        User.objects.filter(
            role__in=claim_roles,
            is_active=True,
            deleted_at__isnull=True,
        )
        .annotate(
            open_cases=Count(
                "reports_assigned",
                filter=Q(reports_assigned__status__in=OPEN_STATUSES),
                distinct=True,
            ),
            category_cases=Count(
                "reports_assigned",
                filter=Q(reports_assigned__category_id=report.category_id)
                if report is not None
                else Q(pk__isnull=True),
                distinct=True,
            ),
            resolved_cases=Count(
                "reports_assigned",
                filter=Q(reports_assigned__status=ReportStatus.RESOLVED),
                distinct=True,
            ),
        )
    )
    if report is not None:
        queryset = queryset.exclude(reports_involved_in=report)
    if exclude_user is not None:
        queryset = queryset.exclude(pk=exclude_user.pk)
    return queryset


def _availability_factor(person):
    if not person.has_active_access():
        return None
    return 1.0 if person.is_available else 0.35


def recommend_assignees(report, limit=None):
    """Rank eligible people for one report, with a human-readable reason each."""
    settings_obj = SystemSettings.load()
    weights = _weights(settings_obj)
    limit = limit or settings_obj.recommendation_count

    people = list(_base_queryset(report))
    ceiling = _workload_ceiling(people)
    department_key = (report.category.default_department or "").strip().lower()

    results = []
    for person in people:
        availability = _availability_factor(person)
        if availability is None:
            continue  # account cannot work right now: a hard filter, not a score

        reasons = []

        # Expertise: history with this category, not a claimed qualification.
        if person.category_cases:
            expertise = min(1.0, person.category_cases / 3)
            reasons.append(
                f"Has handled {person.category_cases} "
                f"{report.category.name} case{'s' if person.category_cases != 1 else ''}"
            )
        else:
            expertise = 0.0
            reasons.append(f"No {report.category.name} history yet")

        # Workload: fewer open cases is better; the least busy scores 1.0.
        if ceiling:
            workload = 1.0 - (person.open_cases / ceiling)
        else:
            workload = 1.0
        reasons.append(
            f"{person.open_cases} open case{'s' if person.open_cases != 1 else ''}"
        )

        # Department: only meaningful when the category names one.
        if department_key:
            matches = (person.department or "").strip().lower() == department_key
            department = 1.0 if matches else 0.0
            reasons.append(
                f"{person.department} department match"
                if matches
                else f"Outside {report.category.default_department}"
            )
        else:
            department = 0.0
            reasons.append("No department set on this category")

        reasons.append("Available" if person.is_available else "Marked unavailable")

        score = (
            weights["expertise"] * expertise
            + weights["workload"] * workload
            + weights["department"] * department
            + weights["availability"] * (availability if availability else 0)
        )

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
                "category_cases": person.category_cases,
                "resolved_cases": person.resolved_cases,
                "is_available": person.is_available,
                "score": round(score, 1),
                "reasons": reasons,
            }
        )

    results.sort(key=lambda item: (-item["score"], item["open_cases"]))
    return results[:limit]


def recommend_reports_for(user, limit=5):
    """The pool reports this person is best placed to take, with reasons."""
    reports = (
        Report.objects.filter(assigned_to__isnull=True, status__in=OPEN_STATUSES)
        .exclude(involved_staff=user)
        .select_related("category")
    )
    if not has_permission(user, "reports.view_unassigned"):
        return []

    weights = _weights(SystemSettings.load())
    my_open = (
        Report.objects.filter(assigned_to=user, status__in=OPEN_STATUSES).count()
    )
    my_departments = {
        (field or "").strip().lower()
        for field in [user.department]
        if (field or "").strip()
    }
    # Category history for this person, in one query.
    history = dict(
        Report.objects.filter(assigned_to=user)
        .values_list("category_id")
        .annotate(count=Count("id"))
    )
    max_history = max(history.values()) if history else 0

    scored = []
    for report in reports:
        reasons = []
        history_count = history.get(report.category_id, 0)
        expertise = (history_count / max_history) if max_history else 0.0
        if history_count:
            reasons.append(f"You have handled {history_count} of these before")

        workload = 1.0 / (1 + my_open)
        reasons.append(
            f"You currently hold {my_open} open case{'s' if my_open != 1 else ''}"
        )

        category_department = (report.category.default_department or "").strip().lower()
        matches_department = bool(category_department) and category_department in my_departments
        department = 1.0 if matches_department else 0.0
        if matches_department:
            reasons.append(f"Matches your {user.department} department")

        availability = 1.0 if user.is_available else 0.35
        reasons.append("You are marked available" if user.is_available else "You are marked unavailable")

        score = (
            weights["expertise"] * expertise
            + weights["workload"] * workload
            + weights["department"] * department
            + weights["availability"] * availability
        )
        scored.append(
            {
                "report": report.pk,
                "report_number": report.report_number,
                "reference": f"#{report.report_number}",
                "title": report.title,
                "category": report.category.name,
                "priority": report.priority,
                "created_at": report.created_at,
                "waiting_hours": round(
                    (timezone.now() - report.created_at).total_seconds() / 3600, 1
                ),
                "score": round(score, 1),
                "reasons": reasons,
            }
        )

    scored.sort(key=lambda item: (-item["score"], -item["waiting_hours"]))
    return scored[:limit]


def transfer_suggestions(report, limit=5):
    """Who oversight or a handler should consider offering this report to."""
    return recommend_assignees(report, limit=limit)


def eligible_people_for_transfer(report, exclude_user=None):
    queryset = eligible_claimers(report, _base_queryset())
    if exclude_user is not None:
        queryset = queryset.exclude(pk=exclude_user.pk)
    return queryset
