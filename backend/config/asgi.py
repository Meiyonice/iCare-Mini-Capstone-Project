"""
ASGI config for config project.

It exposes the ASGI callable as a module-level variable named ``application``.

HTTP still goes through Django exactly as before. WebSocket connections are
routed to the small report-chat consumer, which only signals that a thread
changed; message bodies continue to come from the REST API.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# Build the HTTP application first. Importing the WebSocket routing below
# imports models, and that needs Django's app registry to be ready.
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402

from reports.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": URLRouter(websocket_urlpatterns),
    }
)
