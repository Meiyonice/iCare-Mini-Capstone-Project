import mimetypes
import posixpath
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

# Profile pictures are the only media a browser may fetch by URL: an <img> tag
# cannot send the Bearer token. Report evidence is never served from here — it
# must go through GET /api/reports/attachments/<id>/ so the report permission
# check and the audit entry always apply.
PUBLIC_MEDIA_PREFIXES = ("avatars/",)


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    """Liveness probe: reports whether this API can reach its database."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        database = "ok"
    except Exception:
        database = "error"

    return Response(
        {
            "status": "ok" if database == "ok" else "degraded",
            "service": "icare-api",
            "version": "1.0.0",
            "database": database,
            "time": timezone.now(),
        }
    )


def serve_media(request, path):
    """
    Development-only media route (DEBUG), restricted to public avatars.

    Anything else under MEDIA_ROOT — report evidence in particular — returns
    404, so a leaked /media/reports/<id>/<uuid> URL cannot bypass the API's
    access rules. Normalising the path first prevents ../ traversal.
    """
    relative = posixpath.normpath("/" + path.replace("\\", "/")).lstrip("/")
    if not relative.startswith(PUBLIC_MEDIA_PREFIXES):
        raise Http404("File not found.")

    full_path = (Path(settings.MEDIA_ROOT) / relative).resolve()
    media_root = Path(settings.MEDIA_ROOT).resolve()
    if not str(full_path).startswith(str(media_root)) or not full_path.is_file():
        raise Http404("File not found.")

    content_type, _ = mimetypes.guess_type(str(full_path))
    response = FileResponse(
        open(full_path, "rb"), content_type=content_type or "application/octet-stream"
    )
    response["Cache-Control"] = "private, max-age=300"
    return response
