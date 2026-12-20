from __future__ import annotations

import copy
from typing import Any

import pytest

SHA_A = "a" * 64
SHA_B = "b" * 64


@pytest.fixture
def manifest_dict() -> dict[str, Any]:
    """kit-object.yaml v1.1 valid (objek ui-copy + wiring Django)."""
    return {
        "schema_version": "1.1",
        "namespace": "official",
        "slug": "modal-crud-htmx",
        "version": "1.0.0",
        "type": "ui-copy",
        "meta": {
            "title": "Modal Form & Tabel CRUD",
            "summary": "Halaman daftar data dengan pencarian langsung dan modal tambah/ubah.",
            "category": "Halaman & UI",
            "author": "Rahadian Hadi",
        },
        "compatibility": {"stack": "django", "runtime": {"python": ">=3.12"}},
        "install": {
            "copy_files": [{"src": "templates/cotton/modal_form.html", "dest": "templates/cotton/modal_form.html"}],
            "wiring": {
                "django_apps": ["kit_audit"],
                "url_includes": [{"prefix": "audit/", "module": "kit_audit.urls"}],
                "middleware": ["kit_audit.middleware.AuditMiddleware"],
            },
            "env_contract": [{"key": "AUDIT_RETENTION_DAYS", "description": "Hari retensi", "example": "365"}],
        },
        "usage": {"quick_start": "Gunakan <c-modal-form>.", "ai_hint": "Jangan buat modal baru."},
    }


@pytest.fixture
def manifest_factory(manifest_dict):
    def make(**overrides: Any) -> dict[str, Any]:
        data = copy.deepcopy(manifest_dict)
        data.update(overrides)
        return data

    return make


@pytest.fixture
def lock_v10_toml() -> str:
    """kit.lock.toml v1.0 persis seperti contoh docs/11-SCHEMA-SPEC.md."""
    return f"""
schema_version = "1.0"
generated_by = "radian-kit 0.1.0"
generated_at = "2026-12-13T09:30:00+07:00"

[template]
ref = "@official/django-web@1.0.0"
version = "1.0.0"
manifest_sha256 = "{SHA_A}"

[[objects]]
ref = "@official/audit-log@1.2.0"
namespace = "official"
slug = "audit-log"
version = "1.2.0"
type = "package"
trust_level = "official"
manifest_sha256 = "{SHA_B}"
installed_at = "2026-12-13T09:30:00+07:00"
installed_by = "ui"
is_ejected = false
wiring_apps = ["kit_audit"]
wiring_urls = ["audit/:kit_audit.urls"]
env_keys = ["AUDIT_RETENTION_DAYS"]
files = []

[[objects]]
ref = "@official/modal-crud-htmx@1.0.0"
namespace = "official"
slug = "modal-crud-htmx"
version = "1.0.0"
type = "ui-copy"
trust_level = "official"
manifest_sha256 = "{SHA_B}"
installed_at = "2026-12-13T09:30:00+07:00"
installed_by = "ui"
is_ejected = false
wiring_apps = []
wiring_urls = []
env_keys = []

[[objects.files]]
path = "templates/cotton/modal_form.html"
sha256 = "{SHA_A}"
is_ejected = false
"""


def write_object(root, namespace, slug, *, version="1.0.0", type_="package", title=None, summary=None, **extra):
    """Tulis folder objek valid ke workspace ``root`` dan kembalikan path manifest."""
    import yaml

    data = {
        "schema_version": "1.1",
        "namespace": namespace,
        "slug": slug,
        "version": version,
        "type": type_,
        "meta": {
            "title": title or slug.title(),
            "summary": summary or f"Ringkasan bahasa manusia untuk {slug}.",
            "category": "Fitur Inti Backend",
            "author": "Tester",
            "tags": ["htmx", "auth"],
        },
        "install": {"packages": []},
        "usage": {"quick_start": "Pakai saja.", "ai_hint": "Hint."},
        **extra,
    }
    folder = root / slug
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "kit-object.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def make_object():
    return write_object


# --- fixture lingkungan lengkap untuk planner / installer / verifier ----------------------------


from catalog_builder import FakeRunner  # noqa: E402


@pytest.fixture
def env(tmp_path):
    """Dict berisi db (workspace @official ter-sinkron), fungsi pembuat adapter, dan folder proyek target."""
    from catalog_builder import build_catalog

    from radian_kit.adapters.django import DjangoAdapter
    from radian_kit.core.db import StateDB
    from radian_kit.core.workspaces import add_workspace, sync_workspace

    db = StateDB(tmp_path / "home" / "state.db")
    ws_root = build_catalog(tmp_path / "official-ws")
    add_workspace(db, str(ws_root), namespace="official", trust_level="official")
    assert sync_workspace(db, "official").errors == []
    runner = FakeRunner()
    project = tmp_path / "proj"

    def adapter(root=None):
        return DjangoAdapter(root or project, runner=runner, run_checks=False)

    yield {"db": db, "ws_root": ws_root, "adapter": adapter, "runner": runner, "project": project, "tmp": tmp_path}
    db.close()


@pytest.fixture
def add_object(env):
    """Tambah/ubah objek di workspace ``@official`` dummy lalu sinkronkan indeks."""
    from catalog_builder import manifest, put_object

    from radian_kit.core.workspaces import sync_workspace

    def add(slug, type_="package", install=None, ns="official", files=None, **extra):
        put_object(env["ws_root"], slug, manifest(ns, slug, type_, install or {"packages": []}, **extra), files)
        report = sync_workspace(env["db"], "official")
        assert report.errors == [], report.errors

    return add
