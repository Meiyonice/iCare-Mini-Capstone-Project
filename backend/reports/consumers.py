"""WebSocket doorbell for one report conversation."""

import asyncio

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from accounts.authentication import user_from_access_token
from accounts.models import Role
from reports.models import Report
from reports.permissions import can_view_report
from reports.realtime import staff_group, student_group

AUTH_TIMEOUT_SECONDS = 10


class ReportChatConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.report_id = self.scope["url_route"]["kwargs"]["report_id"]
        self.user = None
        self._joined = []
        self._auth_timer = None
        await self.accept()
        self._auth_timer = asyncio.create_task(self._close_if_unauthenticated())

    async def _close_if_unauthenticated(self):
        await asyncio.sleep(AUTH_TIMEOUT_SECONDS)
        if self.user is None:
            await self.close(code=4401)

    async def disconnect(self, code):
        self._cancel_auth_timer()
        await self._leave_groups()
        self.user = None

    async def receive_json(self, content, **kwargs):
        if self.user is not None:
            return
        if content.get("type") == "authenticate":
            await self._authenticate(content.get("token"))
        else:
            await self.close(code=4401)

    async def _authenticate(self, raw_token):
        user = await self._user_for_token(raw_token)
        if user is None:
            await self.close(code=4401)
            return
        if not await self._may_watch(user):
            await self.close(code=4403)
            return

        self.user = user
        self._cancel_auth_timer()
        group = (
            student_group(self.report_id)
            if user.role == Role.STUDENT
            else staff_group(self.report_id)
        )
        await self.channel_layer.group_add(group, self.channel_name)
        self._joined.append(group)
        await self.send_json(
            {"event": "ready", "report": int(self.report_id), "role": user.role}
        )

    async def report_event(self, event):
        await self.send_json({"event": event["event"], "report": event["report"]})

    def _cancel_auth_timer(self):
        if self._auth_timer is not None:
            self._auth_timer.cancel()
            self._auth_timer = None

    async def _leave_groups(self):
        for group in self._joined:
            await self.channel_layer.group_discard(group, self.channel_name)
        self._joined.clear()

    @database_sync_to_async
    def _user_for_token(self, raw_token):
        return user_from_access_token(raw_token)

    @database_sync_to_async
    def _may_watch(self, user):
        report = Report.objects.filter(pk=self.report_id).first()
        return report is not None and can_view_report(user, report)
