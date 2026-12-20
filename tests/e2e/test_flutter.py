"""W-034: Template @official/flutter-app + objek contoh lewat FlutterAdapter (Copier dan Flutter SDK nyata)."""

from __future__ import annotations

import shutil
import subprocess

import pytest
import yaml
from e2e_catalog import FLUTTER_OBJECTS, FLUTTER_TEMPLATE

from radian_kit.adapters.base import get_adapter
from radian_kit.core import agents_sync as ag
from radian_kit.core.schemas import load_lockfile
from radian_kit.core.validator import validate_object
from radian_kit.core.verifier import verify_project

ROUTES, PROVIDERS = "lib/kit/kit_routes.dart", "lib/kit/kit_providers.dart"


def build(lab, name="fl", add=(), title="Toko Nata"):
    return lab.build(name, FLUTTER_TEMPLATE, add=add, stack="flutter", title=title)


def test_flutter_template_init_has_registry_router_and_package_name(lab):
    root = build(lab)
    kit = yaml.safe_load((root / "kit.yaml").read_text(encoding="utf-8"))
    assert kit["project"]["stack"] == "flutter" and kit["project"]["runtime_version"] == "3.27"
    assert (root / "pubspec.yaml").read_text(encoding="utf-8").startswith("name: toko_nata\n")
    for rel in (
        "lib/main.dart",
        "lib/app.dart",
        "lib/core/router/app_router.dart",
        ROUTES,
        PROVIDERS,
        "test/widget_test.dart",
    ):
        assert (root / rel).is_file(), rel
    assert "kit_routes.dart" in (root / "lib/core/router/app_router.dart").read_text(encoding="utf-8")
    assert "package:toko_nata/app.dart" in (root / "lib/main.dart").read_text(encoding="utf-8")
    assert verify_project(root, lab.adapter(root), db=lab.db).ok
    assert get_adapter("flutter", project_root=root).detect(root).matched


def test_settings_object_installs_with_project_package_name_and_removes_cleanly(lab):
    root = build(lab, "fl-obj", add=FLUTTER_OBJECTS)
    report = verify_project(root, lab.adapter(root), db=lab.db)
    assert report.ok and report.health_status == "healthy", report.human_summary
    assert {o.slug for o in load_lockfile(root / "kit.lock.toml").objects} == set(FLUTTER_OBJECTS)
    routes = (root / ROUTES).read_text(encoding="utf-8")
    assert "package:toko_nata/features/settings/presentation/screens/settings_screen.dart" in routes
    providers = (root / PROVIDERS).read_text(encoding="utf-8")
    assert "const SettingsScreen()" in routes and "ref.watch(settingsProvider)," in providers
    assert "package:toko_nata/" in (root / "lib/features/settings/application/settings_provider.dart").read_text(
        encoding="utf-8"
    )
    lab.change(root, remove=[f"@official/{s}" for s in FLUTTER_OBJECTS])
    assert verify_project(root, lab.adapter(root), db=lab.db).ok
    assert "kitRoutes = <RouteBase>[];" in (root / ROUTES).read_text(encoding="utf-8")


def test_package_name_param_can_be_overridden_explicitly(lab):
    root = lab.build(
        "fl-param",
        FLUTTER_TEMPLATE,
        add=FLUTTER_OBJECTS,
        params={"package_name": "toko_nata"},
        stack="flutter",
        title="Toko Nata",
    )
    assert "package:toko_nata/" in (root / ROUTES).read_text(encoding="utf-8")


def test_django_object_is_rejected_on_flutter_project(lab):
    from radian_kit.core.planner import plan_change

    root = build(lab, "fl-mismatch")
    plan = plan_change(lab.db, root, lab.adapter(root), add=["@official/audit-log"])
    assert not plan.ok and "stack" in plan.human_summary.lower()


def test_agents_md_block_is_stack_specific(lab):
    root = build(lab, "fl-agents")
    ag.sync_agents_md(root)
    text = (root / "AGENTS.md").read_text(encoding="utf-8")
    assert "kit_routes.dart" in text and "stack-flutter" in text and "kit_apps.py" not in text


@pytest.mark.parametrize("slug", [FLUTTER_TEMPLATE, *FLUTTER_OBJECTS])
def test_flutter_objects_pass_kit_validate(lab, slug):
    report = validate_object(lab.db, f"@official/{slug}")
    assert report.ok, report.human_summary


def flutter(root, *args, timeout=600):
    exe = shutil.which("flutter")
    return subprocess.run([exe, *args], cwd=root, capture_output=True, text=True, timeout=timeout)


@pytest.mark.skipif(shutil.which("flutter") is None, reason="Flutter SDK tidak terpasang")
def test_real_flutter_project_passes_pub_get_analyze_and_test(lab):
    """Flutter SDK nyata: aplikasi dari template + objek contoh harus analyze bersih dan semua tesnya lulus."""
    root = build(lab, "fl-real", add=FLUTTER_OBJECTS)
    res = flutter(root, "pub", "get")
    assert res.returncode == 0, res.stdout + res.stderr
    res = flutter(root, "analyze")
    assert res.returncode == 0, res.stdout + res.stderr
    res = flutter(root, "test")
    assert res.returncode == 0, res.stdout + res.stderr
