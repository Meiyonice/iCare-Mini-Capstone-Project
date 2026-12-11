"""Push alerts: the device endpoint and the general message.

The privacy rule is the point of these tests: whatever the notification says,
the message that reaches a lock screen says nothing about it.
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from accounts import push
from accounts.models import Notification, PushDevice, Role, User


def make_user(username="student-1", role=Role.STUDENT):
    return User.objects.create_user(
        username=username,
        password="Care#Student2026",
        role=role,
        full_name="Ana Reyes",
    )


class PushDeviceEndpointTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_sign_in_required(self):
        anonymous = APIClient()
        response = anonymous.post(
            "/api/notifications/device/", {"token": "ExponentPushToken[a]"}
        )
        self.assertEqual(response.status_code, 401)

    def test_register_and_release(self):
        response = self.client.post(
            "/api/notifications/device/",
            {"token": "ExponentPushToken[a]", "platform": "android"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            PushDevice.objects.filter(user=self.user, token="ExponentPushToken[a]").exists()
        )

        response = self.client.delete(
            "/api/notifications/device/", {"token": "ExponentPushToken[a]"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PushDevice.objects.filter(user=self.user).exists())

    def test_a_shared_phone_moves_to_the_new_account(self):
        PushDevice.objects.create(
            user=self.user, token="ExponentPushToken[shared]", platform="android"
        )
        other = make_user("student-2")
        client = APIClient()
        client.force_authenticate(other)
        client.post(
            "/api/notifications/device/",
            {"token": "ExponentPushToken[shared]", "platform": "android"},
        )
        device = PushDevice.objects.get(token="ExponentPushToken[shared]")
        self.assertEqual(device.user, other)

    def test_blank_token_is_rejected(self):
        response = self.client.post("/api/notifications/device/", {"token": ""})
        self.assertEqual(response.status_code, 400)


class PushMessageTests(TestCase):
    def setUp(self):
        self.user = make_user()
        PushDevice.objects.create(
            user=self.user, token="ExponentPushToken[a]", platform="android"
        )

    def test_the_message_never_repeats_the_notification(self):
        payload = push.generic_payload(["ExponentPushToken[a]"])
        message = payload[0]
        self.assertEqual(message["title"], "iCare")
        self.assertEqual(message["body"], push.GENERIC_BODY)
        self.assertNotIn("report", message["body"].lower())
        # A body that names anyone would leak it onto a lock screen.
        self.assertNotIn(self.user.full_name, message["body"])
        self.assertNotIn(self.user.username, message["body"])

    def test_a_new_notification_alerts_the_phone(self):
        # The patch stays open while the queued after-commit hook runs, which
        # is why it wraps the capture rather than sitting inside it.
        with patch("accounts.push.send_generic_pushes") as send:
            with self.captureOnCommitCallbacks(execute=True):
                Notification.objects.create(
                    user=self.user,
                    kind=Notification.Kind.REPORT_UPDATE,
                    title="Guidance replied to RPT-000123",
                    body="Mentioned your class schedule.",
                )
        send.assert_called_once_with(["ExponentPushToken[a]"])

    def test_nothing_is_sent_when_the_feature_is_off(self):
        with self.settings(PUSH_NOTIFICATIONS_ENABLED=False):
            self.assertEqual(push.send_generic_pushes(["ExponentPushToken[a]"]), 0)

    def test_a_disabled_account_gets_no_alert(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.user.refresh_from_db()
        self.assertEqual(push.notify_devices(self.user), 0)
