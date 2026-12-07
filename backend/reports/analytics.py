"""Report trend analytics, shared by the dashboard and the PDF/XLSX exports.

One function builds the series so the chart on screen and the chart in a PDF can
never disagree about the period, the filters or the shape of the data.
"""

from datetime import date, timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

PERIODS = ("today", "yesterday", "this_week", "last_week", "this_month",
           "last_month", "this_year", "last_year", "all_time", "custom")

# What each preset means, written for the export form so the picker explains
# itself instead of only listing names.
PERIOD_LABELS = {
    "today": "Today",
    "yesterday": "Yesterday",
    "this_week": "This week (Monday to today)",
    "last_week": "Last week (Monday to Sunday)",
    "this_month": "This month",
    "last_month": "Last month",
    "this_year": "This year",
    "last_year": "Last year",
    "all_time": "All time",
    "custom": "Custom range",
}


def resolve_period(period, date_from=None, date_to=None, today=None):
    """Turn a preset (or a custom pair) into concrete local dates.

    Returns ``(start, end, label)``. ``start`` is None for "all time", which is
    the only range with no lower bound. Raises ``ValueError`` for a custom range
    that is missing a bound or runs backwards.
    """
    today = today or timezone.localdate()
    period = (period or "this_month").strip()

    if period == "custom":
        if not date_from or not date_to:
            raise ValueError("A custom range needs both a From date and a To date.")
        start = _parse(date_from)
        end = _parse(date_to)
        if start > end:
            raise ValueError("The From date cannot be after the To date.")
        return start, end, f"{start.isoformat()} to {end.isoformat()}"

    if period == "today":
        return today, today, "Today"
    if period == "yesterday":
        day = today - timedelta(days=1)
        return day, day, "Yesterday"
    if period == "this_week":
        start = today - timedelta(days=today.weekday())
        return start, today, "This week"
    if period == "last_week":
        end = today - timedelta(days=today.weekday() + 1)
        start = end - timedelta(days=6)
        return start, end, "Last week"
    if period == "this_month":
        return today.replace(day=1), today, "This month"
    if period == "last_month":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end, "Last month"
    if period == "this_year":
        return today.replace(month=1, day=1), today, "This year"
    if period == "last_year":
        start = today.replace(year=today.year - 1, month=1, day=1)
        return start, start.replace(month=12, day=31), "Last year"
    if period == "all_time":
        return None, today, "All time"
    raise ValueError("Choose one of the listed periods.")


def _parse(value):
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise ValueError("Dates must be written as YYYY-MM-DD.") from exc


def in_range(queryset, field, start, end):
    """Filter a queryset to local dates, inclusive on both ends."""
    if start is not None:
        queryset = queryset.filter(**{f"{field}__date__gte": start})
    if end is not None:
        queryset = queryset.filter(**{f"{field}__date__lte": end})
    return queryset


def trend(queryset, start, end, field="created_at"):
    """Counts per local day, with empty days filled in so the line is honest.

    An "all time" range is bounded by the data itself: from the first record to
    today, capped at a readable number of days.
    """
    # Aggregate over the ids rather than the queryset itself: a scoped report
    # queryset carries DISTINCT (it joins involvements), and SELECT DISTINCT
    # over an aggregate silently collapses equal days into one row.
    model = queryset.model
    ids = queryset.order_by().values("pk")
    counts = dict(
        model.objects.filter(pk__in=ids)
        .annotate(day=TruncDate(field, tzinfo=timezone.get_current_timezone()))
        .values("day")
        .annotate(count=Count("id"))
        .values_list("day", "count")
    )
    if not counts:
        return []

    end = end or timezone.localdate()
    if start is None:
        start = min(counts)
        # A multi-year history would be unreadable day by day; keep the chart to
        # a year of days even when the table below it covers all time.
        if (end - start).days > 366:
            start = end - timedelta(days=365)

    points = []
    day = start
    while day <= end:
        points.append({"date": day.isoformat(), "count": counts.get(day, 0)})
        day += timedelta(days=1)
    return points


def series_summary(points):
    """Totals a dashboard header can show next to the line."""
    total = sum(point["count"] for point in points)
    half = len(points) // 2
    earlier = sum(point["count"] for point in points[:half])
    later = sum(point["count"] for point in points[half:])
    change = None
    if earlier:
        change = round((later - earlier) / earlier * 100, 1)
    return {
        "total": total,
        "earlier": earlier,
        "later": later,
        "change_percent": change,
        "peak": max(points, key=lambda point: point["count"]) if points else None,
    }
