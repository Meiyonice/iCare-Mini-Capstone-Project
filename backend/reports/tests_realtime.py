"""Live conversation: WebSocket auth, room privacy and view broadcast hooks.

The socket only carries a doorbell, so these tests check who may connect, which
room they land in, and that each message/status path rings the right room.
"""

import asyncio
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.layers import channel_layers, get_channel_layer
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import Role, User
from accounts.services import session_fingerprint
from reports.catalog import routing_for
from reports.coordination import setup_involvements
from reports.models import Category, Report, ReportType
from reports.realtime import broadcast_report_event, staff_group, student_group
from reports.routing import websocket_urlpatterns

TEST_CHANNEL_LAYERS = {
    "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
}


def make_user(username, role, department=""):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        department=department,
        full_name=username.replace(".", " ").title(),
    )


def make_report(student, category):
    owning, involved = routing_for([category.slug], False)
    report = Report.objects.create(
        report_type=ReportType.CONFIDENTIAL,
        title="Concern",
        description="A detailed description of the concern for testing.",
        submitted_by=student,
        owning_department=owning,
        staff_involved=False,
    )
    report.categories.set([category])
    setup_involvements(report, owning, involved)
    return report


def access_token(user):
    token = AccessToken.for_user(user)
    token["must_change_password"] = False
    token["pwd"] = session_fingerprint(user)
    return str(token)


@override_settings(CHANNEL_LAYERS=TEST_CHANNEL_LAYERS)
class ReportChatConsumerTests(TransactionTestCase):
    def setUp(self):
        # A settings override does not rebuild an already cached layer.
        channel_layers.backends.clear()
        self.addCleanup(channel_layers.backends.clear)
        self.category = Category.objects.get(slug="bullying")
        self.student = make_user("2023-00901", Role.STUDENT)
        self.other_student = make_user("2023-00902", Role.STUDENT)
        self.staff = make_user("STF-2026-0901", Role.PERSONNEL, "GUIDANCE")
        self.report = make_report(self.student, self.category)

    def socket(self, report=None):
        return WebsocketCommunicator(
            URLRouter(websocket_urlpatterns),
            f"/ws/reports/{(report or self.report).pk}/",
        )

    async def connect_as(self, user, report=None):
        communicator = self.socket(report)
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to(
            {"type": "authenticate", "token": access_token(user)}
        )
        ready = await communicator.receive_json_from(timeout=2)
        self.assertEqual(ready["event"], "ready")
        self.assertEqual(ready["report"], self.report.pk)
        return communicator

    async def test_a_valid_token_joins_the_conversation(self):
        communicator = await self.connect_as(self.staff)
        await communicator.disconnect()

    async def test_a_missing_or_invalid_token_is_closed(self):
        communicator = self.socket()
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to(
            {"type": "authenticate", "token": "not-a-real-token"}
        )
        output = await communicator.receive_output(timeout=2)
        self.assertEqual(output["type"], "websocket.close")
        self.assertEqual(output["code"], 4401)

    async def test_a_student_cannot_watch_another_students_report(self):
        communicator = self.socket()
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to(
            {"type": "authenticate", "token": access_token(self.other_student)}
        )
        output = await communicator.receive_output(timeout=2)
        self.assertEqual(output["type"], "websocket.close")
        self.assertEqual(output["code"], 4403)

    async def test_staff_and_student_rooms_are_separate(self):
        student_socket = await self.connect_as(self.student)
        staff_socket = await self.connect_as(self.staff)
        layer = get_channel_layer()
        payload = {
            "type": "report.event",
            "event": "message",
            "report": self.report.pk,
        }

        # A public reply rings both rooms.
        await layer.group_send(student_group(self.report.pk), payload)
        self.assertEqual(
            await student_socket.receive_json_from(timeout=2),
            {"event": "message", "report": self.report.pk},
        )
        await layer.group_send(staff_group(self.report.pk), payload)
        self.assertEqual(
            await staff_socket.receive_json_from(timeout=2),
            {"event": "message", "report": self.report.pk},
        )

        # An internal note rings the staff room only; the student never sees it.
        await layer.group_send(staff_group(self.report.pk), payload)
        self.assertEqual(
            await staff_socket.receive_json_from(timeout=2),
            {"event": "message", "report": self.report.pk},
        )
        self.assertTrue(await student_socket.receive_nothing(timeout=0.2))

        await student_socket.disconnect()
        await staff_socket.disconnect()


@override_settings(CHANNEL_LAYERS=TEST_CHANNEL_LAYERS)
class BroadcastHelperTests(TransactionTestCase):
    def setUp(self):
        channel_layers.backends.clear()
        self.addCleanup(channel_layers.backends.clear)
        self.category = Category.objects.get(slug="bullying")
        self.student = make_user("2023-00903", Role.STUDENT)
        self.report = make_report(self.student, self.category)

    async def _expect_no_event(self, layer, channel):
        with self.assertRaises(asyncio.TimeoutError):
            await asyncio.wait_for(layer.receive(channel), timeout=0.2)

    def test_staff_only_broadcast_skips_the_student_room(self):
        layer = get_channel_layer()
        staff_channel = async_to_sync(layer.new_channel)()
        student_channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)(staff_group(self.report.pk), staff_channel)
        async_to_sync(layer.group_add)(student_group(self.report.pk), student_channel)

        broadcast_report_event(self.report.pk, "message", include_student=False)

        self.assertEqual(
            async_to_sync(layer.receive)(staff_channel),
            {"type": "report.event", "event": "message", "report": self.report.pk},
        )
        # The student channel must stay empty. `receive` blocks until a message
        # arrives, so wait a moment for one instead of hanging the test.
        async_to_sync(self._expect_no_event)(layer, student_channel)


@override_settings(CHANNEL_LAYERS=TEST_CHANNEL_LAYERS)
class MessageBroadcastHookTests(TransactionTestCase):
    def setUp(self):
        channel_layers.backends.clear()
        self.addCleanup(channel_layers.backends.clear)
        self.category = Category.objects.get(slug="bullying")
        self.student = make_user("2023-00904", Role.STUDENT)
        self.staff = make_user("STF-2026-0902", Role.PERSONNEL, "GUIDANCE")
        self.report = make_report(self.student, self.category)
        self.client = APIClient()

    def test_a_staff_reply_rings_both_rooms(self):
        self.client.force_authenticate(self.staff)
        with patch("reports.views.broadcast_report_event") as broadcast:
            response = self.client.post(
                f"/api/reports/staff/{self.report.pk}/messages/",
                {"body": "We are looking into this."},
                format="json",
            )
        self.assertEqual(response.status_code, 201, response.data)
        broadcast.assert_called_once_with(
            self.report.pk, "message", include_student=True
        )

    def test_an_internal_note_rings_the_staff_room_only(self):
        self.client.force_authenticate(self.staff)
        with patch("reports.views.broadcast_report_event") as broadcast:
            response = self.client.post(
                f"/api/reports/staff/{self.report.pk}/messages/",
                {"body": "Internal context.", "is_internal": True},
                format="json",
            )
        self.assertEqual(response.status_code, 201, response.data)
        broadcast.assert_called_once_with(
            self.report.pk, "message", include_student=False
        )

    def test_a_student_message_rings_the_staff_room_only(self):
        self.client.force_authenticate(self.student)
        with patch("reports.views.broadcast_report_event") as broadcast:
            response = self.client.post(
                f"/api/reports/{self.report.pk}/messages/",
                {"body": "Any update?"},
                format="json",
            )
        self.assertEqual(response.status_code, 201, response.data)
        broadcast.assert_called_once_with(
            self.report.pk, "message", include_student=False
        )

    def test_a_status_change_rings_both_rooms(self):
        self.client.force_authenticate(self.staff)
        with patch("reports.views.broadcast_report_event") as broadcast:
            response = self.client.post(
                f"/api/reports/staff/{self.report.pk}/status/",
                {"status": "in_progress"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        broadcast.assert_called_once_with(self.report.pk, "status")
