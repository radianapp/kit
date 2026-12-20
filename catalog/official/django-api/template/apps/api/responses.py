"""Envelope respons standar: {"status": "ok"|"error", "data": ..., "error": {...}}."""
from rest_framework.response import Response
from rest_framework.views import exception_handler


def ok(data=None, status=200) -> Response:
    return Response({"status": "ok", "data": data}, status=status)


def envelope_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    detail = response.data
    response.data = {
        "status": "error",
        "error": {"code": response.status_code, "message": str(getattr(exc, "detail", exc)), "detail": detail},
    }
    return response
