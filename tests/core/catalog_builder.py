"""Katalog @official dummy untuk uji planner/installer/verifier (data sintetis, tanpa rahasia)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

MANAGE = 'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")\n'
SETTINGS = 'ROOT_URLCONF = "config.urls"\nINSTALLED_APPS = []\nMIDDLEWARE = []\n'


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))  # LF di semua OS


def manifest(ns: str, slug: str, type_: str, install: dict[str, Any], **extra: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": "1.1",
        "namespace": ns,
        "slug": slug,
        "version": "1.0.0",
        "type": type_,
        "meta": {
            "title": slug.replace("-", " ").title(),
            "summary": f"Ringkasan bahasa manusia untuk {slug}.",
            "category": "Uji",
            "author": "Tester",
        },
        "install": install,
        "usage": {"quick_start": "Pakai saja.", "ai_hint": "Hint."},
    }
    data.update(extra)
    return data


def put_object(root: Path, slug: str, data: dict[str, Any], files: dict[str, str] | None = None) -> Path:
    folder = root / slug
    _write(folder / "kit-object.yaml", yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    for rel, content in (files or {}).items():
        _write(folder / rel, content)
    return folder


def build_catalog(root: Path, ns: str = "official") -> Path:
    """Isi ``root`` dengan template ``django-web`` + 4 objek: dasa-ui-base, modal-crud-htmx, auth-rbac, audit-log."""
    root.mkdir(parents=True, exist_ok=True)
    put_object(
        root,
        "django-web",
        manifest(ns, "django-web", "template", {"copier_source": "./template"}),
        {
            "template/copier.yml": "project_name:\n  type: str\n  default: Demo\n",
            "template/manage.py": MANAGE,
            "template/pyproject.toml": '[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = ["django>=5.2"]\n',
            "template/config/__init__.py": "",
            "template/config/settings.py": SETTINGS,
            "template/config/urls.py": "urlpatterns = []\n",
            "template/config/kit_apps.py": "KIT_INSTALLED_APPS: list[str] = []\n",
            "template/config/kit_urls.py": "KIT_URLPATTERNS: list = []\n",
            "template/config/kit_middleware.py": "KIT_MIDDLEWARE: list[str] = []\n",
            "template/README.md.jinja": "# {{ project_name }}\n",
        },
    )
    put_object(
        root,
        "dasa-ui-base",
        manifest(
            ns,
            "dasa-ui-base",
            "ui-copy",
            {"copy_files": [{"src": "files/base.html", "dest": "templates/base.html"}]},
            parameters=[{"name": "brand", "label": "Merek", "type": "string", "default": "Aplikasi"}],
        ),
        {"files/base.html": "<title>[[ brand ]]</title>\n{{ django_var }}\n"},
    )
    put_object(
        root,
        "modal-crud-htmx",
        manifest(
            ns,
            "modal-crud-htmx",
            "ui-copy",
            {
                "copy_files": [
                    {"src": "files/modal.html", "dest": "templates/cotton/modal.html"},
                    {"src": "files/table.html", "dest": "apps/[[ app_name ]]/templates/table.html"},
                ],
                "wiring": {"url_includes": [{"prefix": "items/", "module": "apps.items.urls"}]},
            },
            requires=[f"@{ns}/dasa-ui-base@>=1.0.0"],
            parameters=[
                {"name": "app_name", "label": "Nama modul", "type": "string", "default": "items"},
                {"name": "dense", "label": "Padat", "type": "bool", "default": False},
            ],
        ),
        {
            "files/modal.html": "<dialog>[[ app_name ]] dense=[[ dense ]]</dialog>\n",
            "files/table.html": "<table></table>\n",
        },
    )
    put_object(
        root,
        "auth-rbac",
        manifest(
            ns,
            "auth-rbac",
            "package",
            {"packages": ["django-allauth>=65"], "wiring": {"django_apps": ["kit_auth"]}},
        ),
    )
    put_object(
        root,
        "audit-log",
        manifest(
            ns,
            "audit-log",
            "package",
            {
                "packages": ["django-auditlog"],
                "dev_packages": ["pytest-django"],
                "has_migrations": True,
                "wiring": {
                    "django_apps": ["kit_audit"],
                    "url_includes": [{"prefix": "audit/", "module": "kit_audit.urls"}],
                    "middleware": ["kit_audit.middleware.AuditMiddleware"],
                },
                "env_contract": [{"key": "AUDIT_RETENTION_DAYS", "description": "Hari retensi", "example": "365"}],
            },
            requires=[f"@{ns}/auth-rbac@>=1.0.0"],
        ),
    )
    return root


class FakeRunner:
    """Pengganti ``uv``: mencatat perintah, tidak menjalankan apa pun."""

    def __init__(self, code: int = 0, output: str = ""):
        self.calls: list[list[str]] = []
        self.code, self.output = code, output

    def __call__(self, cmd, cwd, timeout):
        self.calls.append(list(cmd))
        return self.code, self.output
