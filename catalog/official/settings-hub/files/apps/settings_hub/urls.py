from django.urls import path

from . import views

app_name = "settings_hub"
urlpatterns = [path("", views.SettingsHomeView.as_view(), name="index")]
