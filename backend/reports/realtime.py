"""Broadcast report change events to open conversation sockets."""

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def staff_group(report_id):
    return f"report-chat-{int(report_id)}"


def student_group(report_id):
    return f"report-chat-student-{int(report_id)}"


def broadcast_report_event(report_id, event, *, include_student=True):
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
            logger.warning(
                "Could not broadcast %s for report %s to %s",
                event,
                report_id,
                group,
                exc_info=True,
            )
