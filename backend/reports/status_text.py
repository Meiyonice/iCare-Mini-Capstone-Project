"""Plain-language explanations of a case status.

Shown in the student timeline, the mobile help screen and the web help page, so
a status always means the same thing wherever it appears.
"""

MEANINGS = {
    "submitted": (
        "Your report has been received and is waiting for the office responsible "
        "for it to open it."
    ),
    "under_review": "The office is reading what you shared and deciding what to do next.",
    "in_progress": "The office is acting on your report.",
    "awaiting_info": (
        "The office needs more information from you. Reply in the report's "
        "conversation so it can continue."
    ),
    "resolved": "The office considers the concern addressed.",
    "closed": "The case is closed. The conversation stays readable as a record.",
}

# The order a case usually moves through, used by the help screens.
TIMELINE = [
    ("submitted", "Received"),
    ("under_review", "In review"),
    ("in_progress", "Being handled"),
    ("awaiting_info", "Waiting for you"),
    ("resolved", "Resolved"),
    ("closed", "Closed"),
]


def describe(status):
    return MEANINGS.get(status, "")


def timeline_payload(history):
    """A student-safe history: what changed and when, never who or why internally.

    The staff note attached to a status change can carry internal reasoning, so
    it is deliberately not part of this payload.
    """
    entries = []
    for entry in sorted(history, key=lambda item: item.created_at):
        entries.append(
            {
                "status": entry.to_status,
                "label": entry.get_to_status_display(),
                "meaning": describe(entry.to_status),
                "at": entry.created_at,
            }
        )
    return entries
