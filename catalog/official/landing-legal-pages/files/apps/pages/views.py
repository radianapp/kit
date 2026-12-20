from django.views.generic import TemplateView


class LandingView(TemplateView):
    template_name = "pages/landing.html"


class AboutView(TemplateView):
    template_name = "pages/about.html"


class TermsView(TemplateView):
    template_name = "pages/terms.html"


class PrivacyView(TemplateView):
    template_name = "pages/privacy.html"
