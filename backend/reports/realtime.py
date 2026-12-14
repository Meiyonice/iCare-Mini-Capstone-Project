"""Push a small change signal to the open report threads.

Only an event name and a report id travel over the socket. Clients then re-fetch
the thread through the REST API, which remains the source of truth for message
bodies, internal-note filtering, permissions, read markers and ordering.
"""

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def staff_group(report_id):
    """Everyone on the staff side of one report, internal notes included."""
    return f"report-chat-{int(report_id)}"


def student_group(report_id):
    """The reporter of one report; never receives an internal note."""
    return f"report-chat-student-{int(report_id)}"


def broadcast_report_event(report_id, event, *, include_student=True):
    """Tell connected clients that a thread or status changed.

    ``event`` is ``"message"`` or ``"status"``. A missing channel layer is not
    an error: the REST fallback still keeps every screen current, just later.
    """
    layer = get_channel_layer()
    if layer is None:
        return
    payload = {"type": "report.event", "event": event, "report": int(report_id)}
    groups = [staff_group(report_id)]
    if include_student:
        groups.append(student_group(report_id))
    for group in groups:
        try:
            async_to_sync(layer.group_send)(group, payload)
        except Exception:
            # A push failure must never fail the message POST. The REST
            # fallback still delivers it, just on the next poll.
            logger.warning(
                "Could not broadcast %s for report %s to %s",
                event,
                report_id,
                group,
                exc_info=True,
            )
