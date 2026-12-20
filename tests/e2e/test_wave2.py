"""W-032: 8 komponen Gelombang 2 terpasang di kedua Template Utama, lolos verify, dan berjalan di Django nyata."""

from __future__ import annotations

import subprocess
import sys

import pytest
from e2e_catalog import OFFICIAL, TEMPLATES, WAVE2, WAVE2_UI
from test_real_django import have, manage

from radian_kit.core.schemas import load_kit_object, load_lockfile
from radian_kit.core.verifier import verify_project


def test_wave2_has_eight_components_across_remaining_categories():
    cats = {load_kit_object(OFFICIAL / s / "kit-object.yaml").meta.category for s in WAVE2}
    assert len(WAVE2) == 8 and len(set(WAVE2)) == 8
    assert cats == {
        "Fondasi UI & Layout",
        "Komponen UI Interaktif",
        "Halaman Publik & Legal",
        "Fitur Inti Backend",
        "Modul AI & Background",
        "Perintah Kerja & DevOps",
    }


@pytest.mark.parametrize("template", TEMPLATES)
def test_wave2_installs_on_each_template_and_verifies(lab, template):
    root = lab.build(f"w2-{template}", template, add=WAVE2)
    report = verify_project(root, lab.adapter(root), db=lab.db)
    assert report.ok and report.health_status == "healthy", report.human_summary
    lock = load_lockfile(root / "kit.lock.toml")
    assert set(WAVE2) <= {o.slug for o in lock.objects} and "dasa-ui-base" in {o.slug for o in lock.objects}
    urls = (root / "config" / "kit_urls.py").read_text(encoding="utf-8")
    mw = (root / "config" / "kit_middleware.py").read_text(encoding="utf-8")
    apps = (root / "config" / "kit_apps.py").read_text(encoding="utf-8")
    assert "apps.settings_hub.urls" in urls and "MaintenanceMiddleware" in mw and '"storages"' in apps
    assert (root / ".github" / "workflows" / "ci.yml").is_file() and (root / "config" / "celery_app.py").is_file()


def test_wave2_removal_leaves_project_verified(lab):
    root = lab.build("w2rm", "django-web", add=("settings-hub", "maintenance-page", "object-storage"))
    lab.change(root, remove=[f"@official/{s}" for s in ("settings-hub", "maintenance-page", "object-storage")])
    assert verify_project(root, lab.adapter(root), db=lab.db).ok
    assert not any((root / "apps" / "settings_hub").rglob("*.py")) and not (root / "config" / "storage.py").exists()


def test_wave2_params_substituted_and_no_marker_left(lab):
    root = lab.build(
        "w2p",
        "django-web",
        add=("auth-layout", "maintenance-page", "github-actions-ci", "celery-worker", "search-filter-bar"),
        params={
            "brand_name": "Toko Maju",
            "card_width": "360px",
            "contact_email": "bantu@toko.id",
            "python_version": "3.13",
            "project_slug": "toko",
            "debounce_ms": 450,
            "param_name": "cari",
        },
    )
    read = lambda *p: (root.joinpath(*p)).read_text(encoding="utf-8")  # noqa: E731
    assert "Toko Maju" in read("templates", "cotton", "auth", "layout.html") and "360px" in read(
        "static", "css", "auth-layout.css"
    )
    assert "bantu@toko.id" in read("templates", "maintenance.html")
    assert "3.13" in read(".github", "workflows", "ci.yml") and 'Celery("toko")' in read("config", "celery_app.py")
    bar = read("templates", "cotton", "search_bar.html")
    assert "delay:450ms" in bar and 'name="cari"' in bar
    for p in root.rglob("*"):
        if p.is_file() and p.suffix in {".html", ".css", ".py", ".yml"}:
            assert "[[" not in p.read_text(encoding="utf-8") or p.name == "base.py", p


UI_RUN = """
import os
import django
django.setup()
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
call_command('migrate', verbosity=0, interactive=False)
User = get_user_model()
c = Client()
assert c.get('/settings/').status_code == 302  # wajib login
c.force_login(User.objects.create_user('ani', password='x'))
r = c.get('/settings/')
assert r.status_code == 200 and 'Pengaturan' in r.content.decode(), r.status_code
os.environ['MAINTENANCE_MODE'] = 'true'
m = Client().get('/anything/')
assert m.status_code == 503 and m['Retry-After'] and 'Pemeliharaan' in m.content.decode(), m.status_code
assert Client().get('/health/').status_code == 200  # health tetap menjawab saat pemeliharaan
os.environ['MAINTENANCE_MODE'] = 'false'
assert Client().get('/health/').status_code == 200
from apps.search_ui.filters import apply_search
User.objects.create_user('budi'); User.objects.create_user('sari')
qs = User.objects.all()
assert apply_search(qs, 'BUD', ['username']).count() == 1
assert apply_search(qs, '  ', ['username']).count() == 3
assert apply_search(qs, 'zzz', ['username', 'email']).count() == 0
print('W2-UI-OK')
"""


@pytest.mark.skipif(not have("django", "environ"), reason="Django tidak terpasang")
def test_real_django_wave2_ui_components_work(lab):
    root = lab.build("w2ui", "django-web", add=WAVE2_UI)
    assert manage(root, "check").returncode == 0
    res = subprocess.run(
        [sys.executable, "-c", UI_RUN],
        cwd=root,
        env={**__import__("os").environ, "DJANGO_SETTINGS_MODULE": "config.settings.test"},
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert "W2-UI-OK" in res.stdout, res.stdout + res.stderr


@pytest.mark.skipif(
    not have("django", "environ", "storages", "celery", "redis"), reason="django-storages/celery/redis tidak terpasang"
)
def test_real_django_wave2_backend_components_work(lab):
    root = lab.build("w2be", "django-web", add=("object-storage", "celery-worker"))
    assert manage(root, "check").returncode == 0
    code = (
        "import os\n"
        "from config.storage import build_storages\n"
        "assert build_storages({})['default']['BACKEND'].endswith('FileSystemStorage')\n"
        "s = build_storages({'S3_BUCKET': 'b', 'S3_ENDPOINT_URL': 'http://m:9000'})['default']\n"
        "assert s['BACKEND'] == 'storages.backends.s3.S3Storage' and s['OPTIONS']['endpoint_url'] == 'http://m:9000'\n"
        "os.environ['CELERY_EAGER'] = 'true'\n"
        "from config.celery_app import app\n"
        "from apps.core.tasks import ping\n"
        "assert ping.delay().get() == 'pong' and app.conf.task_default_queue == 'app'\n"
        "print('W2-BE-OK')\n"
    )
    res = subprocess.run(
        [sys.executable, "-c", code],
        cwd=root,
        env={**__import__("os").environ, "DJANGO_SETTINGS_MODULE": "config.settings.test"},
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert "W2-BE-OK" in res.stdout, res.stdout + res.stderr


@pytest.mark.skipif(not have("django", "environ", "pytest_django", "factory"), reason="factory-boy tidak terpasang")
def test_real_django_pytest_factory_setup_runs_project_tests(lab):
    root = lab.build("w2fx", "django-web", add=("pytest-factory-setup",))
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-cov", "-o", "addopts="],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert out.returncode == 0, out.stdout + out.stderr
