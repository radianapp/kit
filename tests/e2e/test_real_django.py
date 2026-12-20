"""Uji dengan Django nyata. Dilewati otomatis bila Django (dan dependensi komponennya) tidak terpasang;
CI menjalankannya lewat job ``e2e-django`` dengan ``uv run --with ...``."""

from __future__ import annotations

import importlib.util
import subprocess
import sys

import pytest
from e2e_catalog import UI_ONLY, WAVE1


def have(*mods: str) -> bool:
    return all(importlib.util.find_spec(m) for m in mods)


def manage(root, *args, env_extra=None):
    import os

    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.test", "PYTHONDONTWRITEBYTECODE": "1"}
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, "manage.py", *args], cwd=root, env=env, capture_output=True, text=True, timeout=180
    )


RENDER = """
import django
django.setup()
from django.test import Client
r = Client().get('/')
body = r.content.decode()
assert r.status_code == 200, r.status_code
assert 'Toko Maju' in body, body[:300]
assert 'data-theme="auto"' in body
print('RENDER-OK')
"""


@pytest.mark.skipif(not have("django", "environ"), reason="Django tidak terpasang")
def test_real_django_web_template_passes_check_and_its_own_tests(lab):
    root = lab.build("webcheck", "django-web")
    res = manage(root, "check")
    assert res.returncode == 0, res.stdout + res.stderr
    if have("pytest_django"):
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-cov", "-o", "addopts="],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert out.returncode == 0, out.stdout + out.stderr


@pytest.mark.skipif(not have("django", "environ"), reason="Django tidak terpasang")
def test_real_django_ui_components_render_landing_page(lab):
    root = lab.build(
        "webui",
        "django-web",
        add=(*UI_ONLY, "just-commands"),
        params={"brand_name": "Toko Maju"},
    )
    assert manage(root, "check").returncode == 0
    res = subprocess.run(
        [sys.executable, "-c", RENDER],
        cwd=root,
        env={**__import__("os").environ, "DJANGO_SETTINGS_MODULE": "config.settings.test"},
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert "RENDER-OK" in res.stdout, res.stdout + res.stderr


@pytest.mark.skipif(
    not have("django", "environ", "rest_framework", "drf_spectacular"), reason="DRF/drf-spectacular tidak terpasang"
)
def test_real_django_api_template_checks_and_builds_openapi_schema(lab):
    root = lab.build("apicheck", "django-api")
    assert manage(root, "check").returncode == 0
    res = manage(root, "spectacular", "--validate", "--fail-on-warn", "--file", str(root / "schema.yml"))
    assert res.returncode == 0, res.stdout + res.stderr
    assert (root / "schema.yml").read_text(encoding="utf-8").startswith("openapi:")
    if have("pytest_django"):  # tes bawaan template: 401 tanpa token, envelope respons dengan token
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-cov", "-o", "addopts="],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert out.returncode == 0, out.stdout + out.stderr


PRESET_DJANGO = (
    "dasa-ui-base",
    "landing-legal-pages",
    "auth-rbac",
    "modal-crud-htmx",
    "toast-notifications",
    "audit-log",
    "just-commands",
)

HOME_AND_LOGIN = """
import django
django.setup()
from django.core.management import call_command
from django.test import Client
call_command('migrate', verbosity=0, interactive=False)  # DB uji ada di memori: migrasi di proses yang sama
c = Client()
home = c.get('/')
assert home.status_code == 200, home.status_code
assert 'Toko Nata' in home.content.decode()
login = c.get('/accounts/login/')
body = login.content.decode()
assert login.status_code == 200, login.status_code
assert 'dasa-ui.css' in body and 'auth-card' in body, body[:400]  # tata letak Dasa UI, bukan halaman polos allauth
assert 'Toko Nata' in body
print('HOME-LOGIN-OK')
"""


@pytest.mark.skipif(
    not have("django", "environ", "allauth", "auditlog"), reason="django-allauth/django-auditlog tidak terpasang"
)
def test_real_django_preset_django_serves_home_and_styled_login(lab):
    """Isi preset `django` (W-022): `/` punya halaman awal dan login allauth memakai base.html Dasa UI."""
    root = lab.build("toko", "django-web", add=PRESET_DJANGO, title="Toko Nata")
    assert manage(root, "check").returncode == 0
    res = subprocess.run(
        [sys.executable, "-c", HOME_AND_LOGIN],
        cwd=root,
        env={**__import__("os").environ, "DJANGO_SETTINGS_MODULE": "config.settings.test"},
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert "HOME-LOGIN-OK" in res.stdout, res.stdout + res.stderr


@pytest.mark.skipif(
    not have("django", "environ", "allauth", "auditlog"), reason="django-allauth/django-auditlog tidak terpasang"
)
def test_real_django_full_wave1_set_passes_check_and_migrate(lab):
    root = lab.build("webfull", "django-web", add=WAVE1)
    assert manage(root, "check").returncode == 0
    res = manage(
        root, "migrate", "--run-syncdb", "--noinput", env_extra={"DJANGO_SETTINGS_MODULE": "config.settings.test"}
    )
    assert res.returncode == 0, res.stdout + res.stderr
