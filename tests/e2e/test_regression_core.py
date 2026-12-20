"""QA-028: baseline E2E regresi modul apps.core (model dasar abstrak dan /health/) pada proyek hasil template."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys

import pytest


def have(*mods: str) -> bool:
    return all(importlib.util.find_spec(m) for m in mods)


def run_py(root, code):
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.test", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, timeout=180)


CORE = """
import django
django.setup()
import uuid
from django.apps import apps
from django.test import Client
from django.urls import reverse

from apps.core.models import TimeStampedModel, UUIDModel

assert TimeStampedModel._meta.abstract and UUIDModel._meta.abstract
assert {f.name for f in TimeStampedModel._meta.get_fields()} >= {"created_at", "updated_at"}
assert isinstance(UUIDModel._meta.get_field("id").default(), uuid.UUID)
assert not list(apps.get_app_config("core").get_models())  # core tidak membuat tabel sendiri
r = Client().get(reverse("core-health"))
assert r.status_code == 200 and r.json() == {"status": "ok"}, (r.status_code, r.content)
assert Client().get("/health/", HTTP_HOST="evil.example").status_code == 400  # ALLOWED_HOSTS tetap berlaku
print("CORE-OK")
"""


@pytest.mark.skipif(not have("django", "environ"), reason="Django/django-environ tidak terpasang")
@pytest.mark.parametrize("template", ["django-web", "django-api"])
def test_core_base_models_and_health_regression(lab, template):
    if template == "django-api" and not have("rest_framework", "drf_spectacular"):
        pytest.skip("DRF/drf-spectacular tidak terpasang")
    root = lab.build(f"core-{template}", template)
    res = run_py(root, CORE)
    assert "CORE-OK" in res.stdout, res.stdout + res.stderr
