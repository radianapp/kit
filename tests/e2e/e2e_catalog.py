"""Data katalog resmi untuk tes E2E.

Sengaja bukan ``conftest``: ``from conftest import ...`` bisa memuat ``conftest.py`` folder lain
(mis. ``tests/ui``) karena semua conftest berbagi nama modul yang sama di ``sys.modules``.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OFFICIAL = REPO / "catalog" / "official"

TEMPLATES = ("django-web", "django-api")
WAVE1 = (
    "dasa-ui-base",
    "dashboard-shell",
    "landing-legal-pages",
    "modal-crud-htmx",
    "toast-notifications",
    "auth-rbac",
    "audit-log",
    "just-commands",
)
UI_ONLY = ("dasa-ui-base", "dashboard-shell", "landing-legal-pages", "modal-crud-htmx", "toast-notifications")

WAVE2 = (
    "auth-layout",
    "search-filter-bar",
    "settings-hub",
    "maintenance-page",
    "object-storage",
    "celery-worker",
    "github-actions-ci",
    "pytest-factory-setup",
)
WAVE2_UI = ("auth-layout", "search-filter-bar", "settings-hub", "maintenance-page")

FASTAPI_TEMPLATE = "fastapi-api"
FASTAPI_OBJECTS = ("fastapi-request-id", "fastapi-items-example")
FLUTTER_TEMPLATE = "flutter-app"
FLUTTER_OBJECTS = ("flutter-settings-screen",)
