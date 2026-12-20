"""Mode pemeliharaan: bila MAINTENANCE_MODE aktif, semua halaman membalas 503 kecuali /health/."""
import os

from django.http import HttpResponse
from django.template.loader import render_to_string

EXEMPT_PREFIXES = ("/health/", "/static/")
TRUE_VALUES = {"1", "true", "yes", "on"}


def maintenance_enabled() -> bool:
    return os.environ.get("MAINTENANCE_MODE", "").strip().lower() in TRUE_VALUES


class MaintenanceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if maintenance_enabled() and not request.path.startswith(EXEMPT_PREFIXES):
            body = render_to_string("maintenance.html", request=request)
            response = HttpResponse(body, status=503)
            response["Retry-After"] = "3600"
            return response
        return self.get_response(request)
