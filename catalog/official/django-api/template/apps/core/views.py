from django.db import connection
from django.http import JsonResponse


def health(request):
    """Dipakai Nginx, Docker healthcheck, dan monitoring: cek koneksi database. Jangan tampilkan detail."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
