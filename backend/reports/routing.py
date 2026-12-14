from django.urls import path

from reports import consumers

app_name = "reports_ws"

websocket_urlpatterns = [
    path("ws/reports/<int:report_id>/", consumers.ReportChatConsumer.as_asgi()),
]
