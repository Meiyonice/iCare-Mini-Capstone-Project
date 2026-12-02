from django.db import connection
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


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
