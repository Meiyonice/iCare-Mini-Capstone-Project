"""Push alerts for the phone app.

Privacy is the whole design here. A push is drawn on a lock screen, and anyone
holding the phone can read it: a parent, a classmate, a stranger on a jeepney.
So a push never carries the notification's title, its body, a report reference
or a name. Every push says the same thing — "you have a new update" — and the
student reads the real message inside iCare, behind the password.

Delivery goes through Expo's push service, the same service that issues the
token on the phone. It is a plain HTTPS POST, so no extra package is needed.
Failures are logged and dropped: a push is a convenience, never a reason for a
report update to fail.
"""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"

# What the lock screen shows. Keep it general: no name, no reference, no case
# type, nothing that says why the alert arrived.
GENERIC_TITLE = "iCare"
GENERIC_BODY = "You have a new update in iCare. Open the app to read it."

# Expo accepts up to 100 messages per request.
BATCH_SIZE = 100


def generic_payload(tokens):
    """The message sent to every device, whatever the notification was."""
    return [
        {
            "to": token,
            "title": GENERIC_TITLE,
            "body": GENERIC_BODY,
            "sound": "default",
            "priority": "default",
            "data": {"screen": "updates"},
        }
        for token in tokens
    ]


def send_generic_pushes(tokens):
    """Send one general alert to each token. Never raises."""
    tokens = [token for token in tokens if token]
    if not tokens or not getattr(settings, "PUSH_NOTIFICATIONS_ENABLED", True):
        return 0
    sent = 0
    for start in range(0, len(tokens), BATCH_SIZE):
        batch = tokens[start : start + BATCH_SIZE]
        request = urllib.request.Request(
            EXPO_PUSH_URL,
            data=json.dumps(generic_payload(batch)).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                response.read()
            sent += len(batch)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            logger.warning("Push alert failed for %s device(s): %s", len(batch), exc)
    return sent


def notify_devices_id(user_id):
    """Same as notify_devices, for a signal that must not hold the object."""
    from accounts.models import User

    user = User.objects.filter(pk=user_id).first()
    if user is None:
        return 0
    return notify_devices(user)


def notify_devices(user):
    """Alert every phone this account registered."""
    if user is None:
        return 0
    from accounts.models import User

    if not User.objects.filter(
        pk=user.pk, is_active=True, deleted_at__isnull=True
    ).exists():
        return 0
    return send_generic_pushes(
        list(user.push_devices.values_list("token", flat=True))
    )
