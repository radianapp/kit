"""QA-027: baseline E2E regresi modul apps.accounts (User kustom UUID) pada proyek hasil template."""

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


ACCOUNTS = """
import django
django.setup()
import uuid
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

assert settings.AUTH_USER_MODEL == "accounts.User"
call_command("migrate", "--noinput", verbosity=0)
call_command("makemigrations", "--check", "--dry-run", verbosity=0)  # tidak ada migrasi tertinggal
User = get_user_model()
assert User._meta.label == "accounts.User" and isinstance(User._meta.pk.get_default(), uuid.UUID)
u = User.objects.create_user("budi", email="budi@contoh.test", password="rahasia-panjang-123")
assert isinstance(u.pk, uuid.UUID) and u.check_password("rahasia-panjang-123")
c = Client()
assert c.login(username="budi", password="rahasia-panjang-123")
assert not Client().login(username="budi", password="salah")
User.objects.create_superuser("admin", "a@contoh.test", "rahasia-panjang-123")
c = Client()
assert c.login(username="admin", password="rahasia-panjang-123")
assert c.get("/admin/").status_code == 200
print("ACCOUNTS-OK")
"""


@pytest.mark.skipif(not have("django", "environ"), reason="Django/django-environ tidak terpasang")
@pytest.mark.parametrize("template", ["django-web", "django-api"])
def test_accounts_custom_user_regression(lab, template):
    if template == "django-api" and not have("rest_framework", "drf_spectacular"):
        pytest.skip("DRF/drf-spectacular tidak terpasang")
    root = lab.build(f"acc-{template}", template)
    assert (root / "apps" / "accounts" / "migrations" / "0001_initial.py").is_file()
    res = run_py(root, ACCOUNTS)
    assert "ACCOUNTS-OK" in res.stdout, res.stdout + res.stderr
