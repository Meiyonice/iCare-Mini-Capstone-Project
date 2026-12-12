"""Query-string helpers shared by list endpoints."""

from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError


def parse_date_param(params, key):
    """Return ``?key=YYYY-MM-DD`` as a date, or answer 400 for bad input.

    Passing the raw string into an ORM date lookup raises ``ValidationError``
    inside the query, which escapes as a 500. Parsing here keeps a mistyped
    date a client error instead of a server error.
    """

    value = (params.get(key) or "").strip()
    if not value:
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise ValidationError({key: "Use a valid date in YYYY-MM-DD format."})
    return parsed
