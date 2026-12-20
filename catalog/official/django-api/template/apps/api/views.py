from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view

from .responses import ok

HealthResponse = inline_serializer(
    "HealthResponse",
    {
        "status": serializers.CharField(),
        "data": inline_serializer("HealthData", {"service": serializers.CharField()}),
    },
)


@extend_schema(responses=HealthResponse)
@api_view(["GET"])
def health(request):
    """Pemeriksaan kesehatan layanan (butuh token)."""
    return ok({"service": "up"})
