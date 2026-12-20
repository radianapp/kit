"""W-035: kit validate menguji objek di sandbox tanpa menyentuh proyek/state.db pengguna."""

from __future__ import annotations

import pytest
from catalog_builder import manifest, put_object

from radian_kit.core.validator import validate_object


def names(report):
    return {s.name: s for s in report.steps}


def test_component_passes_full_sandbox_cycle(env):
    report = validate_object(env["db"], "@official/modal-crud-htmx")
    assert report.ok, report.human_summary
    steps = names(report)
    assert steps["manifest"].status == "ok" and steps["cabut bersih"].status == "ok"
    assert "prasyarat otomatis: @official/dasa-ui-base" in steps["ringkasan rencana"].detail
    assert "LULUS" in report.human_summary


def test_package_with_packages_skips_installation(env):
    report = validate_object(env["db"], "@official/auth-rbac")
    assert report.ok and names(report)["paket"].status == "skip" and "django-allauth" in names(report)["paket"].detail
    assert env["runner"].calls == []  # runner pengguna tidak dipakai; sandbox memakai runner no-op


def test_template_object_is_validated_by_init(env):
    report = validate_object(env["db"], "@official/django-web")
    assert report.ok and names(report)["cabut"].status == "skip"


def test_user_state_is_untouched(env):
    before_ws = [tuple(r) for r in env["db"].list_workspaces()]
    before_projects = env["db"].conn.execute("SELECT COUNT(*) FROM managed_projects").fetchone()[0]
    before_audit = env["db"].conn.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
    validate_object(env["db"], "@official/audit-log")
    assert [tuple(r) for r in env["db"].list_workspaces()] == before_ws
    assert env["db"].conn.execute("SELECT COUNT(*) FROM managed_projects").fetchone()[0] == before_projects
    assert env["db"].conn.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0] == before_audit
    assert not (env["project"]).exists()


def test_unknown_ref_fails_at_manifest_step(env):
    report = validate_object(env["db"], "@official/tidak-ada")
    assert not report.ok and names(report)["manifest"].status == "fail"


def test_missing_source_file_fails_plan_step(env, tmp_path):
    folder = tmp_path / "rusak"
    put_object(
        folder,
        "rusak",
        manifest(
            "kontributor", "rusak", "ui-copy", {"copy_files": [{"src": "files/tidak-ada.html", "dest": "x.html"}]}
        ),
    )
    report = validate_object(env["db"], str(folder / "rusak"))
    assert not report.ok and names(report)["rencana pasang"].status == "fail"
    assert "tidak ada" in names(report)["rencana pasang"].detail


def test_folder_target_in_new_namespace_is_validated(env, tmp_path):
    folder = tmp_path / "baru"
    put_object(
        folder,
        "kartu",
        manifest(
            "kontributor", "kartu", "ui-copy", {"copy_files": [{"src": "files/k.html", "dest": "templates/k.html"}]}
        ),
        {"files/k.html": "<div>kartu</div>\n"},
    )
    report = validate_object(env["db"], str(folder / "kartu"))
    assert report.ok, report.human_summary
    assert report.ref == "@kontributor/kartu@1.0.0"
    assert env["db"].get_workspace("kontributor") is None  # workspace sementara hanya ada di sandbox


def test_invalid_manifest_folder_is_reported(env, tmp_path):
    folder = tmp_path / "salah"
    (folder / "x").mkdir(parents=True)
    (folder / "x" / "kit-object.yaml").write_text("schema_version: '1.1'\nslug: x\n", encoding="utf-8")
    report = validate_object(env["db"], str(folder / "x"))
    assert not report.ok and names(report)["manifest"].status == "fail"


def test_keep_preserves_sandbox_folder(env):
    from pathlib import Path

    report = validate_object(env["db"], "@official/auth-rbac", keep=True)
    assert report.ok and Path(report.sandbox, "proj", "kit.yaml").is_file()
    import shutil

    shutil.rmtree(report.sandbox, ignore_errors=True)


@pytest.mark.parametrize("slug", ["dasa-ui-base", "audit-log"])
def test_other_catalog_objects_pass(env, slug):
    assert validate_object(env["db"], f"@official/{slug}").ok
