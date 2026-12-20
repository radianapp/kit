"""URL utama API: admin, skema OpenAPI, dokumentasi, dan rute komponen radian-kit."""
from apps.core.views import health
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from config.kit_urls import KIT_URLPATTERNS

urlpatterns = [
    path("health/", health, name="core-health"),
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.api.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]
urlpatterns += KIT_URLPATTERNS
