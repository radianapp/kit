from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView

from .registry import sections


class SettingsHomeView(LoginRequiredMixin, TemplateView):
    template_name = "settings_hub/index.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["sections"] = sections()
        ctx["app_name"] = "[[ app_name ]]"
        return ctx
