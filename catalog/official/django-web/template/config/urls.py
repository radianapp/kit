"""URL utama. Rute komponen radian-kit digabung dari config/kit_urls.py."""
from apps.core.views import health
from django.contrib import admin
from django.urls import path

from config.kit_urls import KIT_URLPATTERNS

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="core-health"),
]
urlpatterns += KIT_URLPATTERNS
