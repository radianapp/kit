from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import replace

import pytest
import yaml
from catalog_builder import FakeRunner

from radian_kit.adapters.django import DjangoAdapter
from radian_kit.core.installer import (
    Installer,
    InstallError,
    detach_project,
    forget_project,
    prune_audit,
)
from radian_kit.core.planner import plan_change, plan_init
from radian_kit.core.verifier import verify_project

MODAL = "@official/modal-crud-htmx"
REGISTRY = ("config/kit_apps.py", "config/kit_urls.py", "config/kit_middleware.py")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def made(env):
    """Proyek hasil init (template + modal-crud-htmx) yang sudah diterapkan."""
    a = env["adapter"]()
    plan = plan_init(env["db"], env["project"], a, template="@official/django-web", name="Portal", add=[MODAL])
    result = Installer(env["db"], a).apply(plan, actor="ui")
    env["adapter_obj"], env["init_result"] = a, result
    return env


def change(env, **kw):
    return plan_change(env["db"], env["project"], env["adapter_obj"], **kw)


def apply(env, plan, actor="cli"):
    return Installer(env["db"], env["adapter_obj"]).apply(plan, actor=actor)


# --- init ---------------------------------------------------------------------------------------


def test_init_writes_project_recipe_lock_db_and_audit(made):
    root, db = made["project"], made["db"]
    r = made["init_result"]
    assert r.status == "ok" and r.lockfile_updated and r.audit_event_id
    assert (root / "manage.py").is_file() and (root / "README.md").read_text(encoding="utf-8").startswith("# ")
    assert (root / "templates/base.html").read_text(encoding="utf-8").startswith("<title>Aplikasi</title>")
    recipe = yaml.safe_load((root / "kit.yaml").read_text(encoding="utf-8"))
    assert recipe["project"]["slug"] == "portal" and recipe["template"]["ref"] == "@official/django-web@1.0.0"
    assert [o["ref"] for o in recipe["objects"]] == ["@official/dasa-ui-base@1.0.0", f"{MODAL}@1.0.0"]
    lock = tomllib.loads((root / "kit.lock.toml").read_text(encoding="utf-8"))
    assert lock["schema_version"] == "1.1" and lock["template"]["ref"] == "@official/django-web@1.0.0"
    files = {f["path"]: f["sha256"] for o in lock["objects"] for f in o.get("files", [])}
    assert files["templates/base.html"] == sha(root / "templates/base.html")
    assert all(o["installed_by"] == "ui" for o in lock["objects"])
    proj = db.conn.execute("SELECT * FROM managed_projects").fetchone()
    assert (proj["name"], proj["stack"], proj["root_path"]) == ("Portal", "django", str(root.resolve()))
    assert [r["object_ref"] for r in db.list_installed_objects(proj["id"])] == ["@official/dasa-ui-base", MODAL]
    (ev,) = db.list_audit_events(proj["id"])
    assert (ev["action"], ev["status"], ev["actor"]) == ("init", "success", "ui")
    assert "kit_apps" not in ev["detail_json"] or "files_added" in ev["detail_json"]


def test_registry_has_wiring_and_developer_files_untouched(made):
    root = made["project"]
    assert 'path("items/", include("apps.items.urls"))' in (root / "config/kit_urls.py").read_text(encoding="utf-8")
    assert (root / "config/settings.py").read_text(
        encoding="utf-8"
    ) == 'ROOT_URLCONF = "config.urls"\nINSTALLED_APPS = []\nMIDDLEWARE = []\n'
    assert (root / "config/urls.py").read_text(encoding="utf-8") == "urlpatterns = []\n"
    assert made["runner"].calls == []  # tanpa paket -> uv tidak dipanggil


def test_init_does_not_run_migrate_or_any_shell(made, env):
    a = env["adapter"]()
    Installer(env["db"], a).apply(plan_change(env["db"], env["project"], a, add=["audit-log"]))
    flat = [" ".join(c) for c in env["runner"].calls]
    assert flat == ["uv add django-allauth>=65 django-auditlog", "uv add --dev pytest-django"]
    assert not any("migrate" in c for c in flat)


# --- add / remove --------------------------------------------------------------------------------


def test_add_updates_lock_recipe_db_and_is_idempotent(made):
    plan = change(made, add=["audit-log"])
    res = apply(made, plan, actor="mcp-agent")
    assert any("migrate" in s for s in res.next_manual_steps)
    lock = tomllib.loads((made["project"] / "kit.lock.toml").read_text(encoding="utf-8"))
    refs = [o["ref"] for o in lock["objects"]]
    assert refs[-2:] == ["@official/auth-rbac@1.0.0", "@official/audit-log@1.0.0"]
    assert (
        lock["objects"][-1]["env_keys"] == ["AUDIT_RETENTION_DAYS"]
        and lock["objects"][-1]["installed_by"] == "mcp-agent"
    )
    again = change(made, add=["audit-log"])
    assert again.ok and not again.adds and "sudah terpasang" in " ".join(again.warnings)
    assert [e["action"] for e in made["db"].list_audit_events()] == ["add", "init"]


def test_remove_deletes_unmodified_keeps_modified_and_never_touches_data(made):
    root = made["project"]
    (root / "apps/items/templates/table.html").write_text("lokal", encoding="utf-8")
    res = apply(made, change(made, remove=[MODAL]))
    assert res.files_removed == ["templates/cotton/modal.html"]
    assert not (root / "templates/cotton/modal.html").exists()
    assert (root / "apps/items/templates/table.html").read_text(encoding="utf-8") == "lokal"
    assert "items/" not in (root / "config/kit_urls.py").read_text(encoding="utf-8")
    recipe = yaml.safe_load((root / "kit.yaml").read_text(encoding="utf-8"))
    assert [o["ref"] for o in recipe["objects"]] == ["@official/dasa-ui-base@1.0.0"]
    pid = made["db"].conn.execute("SELECT id FROM managed_projects").fetchone()[0]
    assert [r["object_ref"] for r in made["db"].list_installed_objects(pid)] == ["@official/dasa-ui-base"]
    assert made["db"].list_audit_events(pid)[0]["action"] == "remove"


def test_remove_with_migrations_calls_uv_remove_but_explains_data_kept(made):
    apply(made, change(made, add=["audit-log"]))
    made["runner"].calls.clear()
    res = apply(made, change(made, remove=["audit-log"]))
    assert [" ".join(c) for c in made["runner"].calls] == ["uv remove django-auditlog", "uv remove --dev pytest-django"]
    assert any("Data tabel lama" in s for s in res.next_manual_steps)


# --- penolakan -----------------------------------------------------------------------------------


def test_blocked_plan_refused_and_audited(made):
    plan = change(made, add=["@official/ghost"])
    with pytest.raises(InstallError, match="diblokir"):
        apply(made, plan)
    events = made["db"].list_audit_events()
    assert events[0]["status"] == "blocked"


def test_tampered_plan_id_and_stale_plan_rejected(made):
    plan = change(made, add=["auth-rbac"])
    with pytest.raises(InstallError, match="plan_id tidak cocok"):
        apply(made, replace(plan, adds=[], plan_id=plan.plan_id))
    # proyek berubah setelah rencana dibuat -> kedaluwarsa
    (made["project"] / "kit.yaml").write_text(
        (made["project"] / "kit.yaml").read_text(encoding="utf-8") + "# edit\n", encoding="utf-8"
    )
    with pytest.raises(InstallError, match="kedaluwarsa"):
        apply(made, plan)


def test_invalid_actor_and_wrong_adapter(made):
    plan = change(made, add=["auth-rbac"])
    with pytest.raises(InstallError, match="actor"):
        apply(made, plan, actor="root")

    class Other(DjangoAdapter):
        name = "fastapi"

    with pytest.raises(InstallError, match="adapter"):
        Installer(made["db"], Other(made["project"])).apply(plan)


def test_init_into_nonempty_folder_after_planning_is_refused(env):
    a = env["adapter"]()
    plan = plan_init(env["db"], env["project"], a, template="@official/django-web", name="Proyek P")
    env["project"].mkdir()
    (env["project"] / "keep.txt").write_text("milik saya", encoding="utf-8")
    with pytest.raises(InstallError, match="berubah sejak rencana dibuat"):
        Installer(env["db"], a).apply(plan)
    assert (env["project"] / "keep.txt").read_text(encoding="utf-8") == "milik saya"


# --- rollback ------------------------------------------------------------------------------------------


def test_package_failure_rolls_back_files_wiring_and_state(made):
    root = made["project"]
    watched = [*REGISTRY, "kit.yaml", "kit.lock.toml"]
    before = {p: (root / p).read_bytes() for p in watched}
    failing = DjangoAdapter(root, runner=FakeRunner(1, "uv boom"), run_checks=False)
    made["adapter_obj"] = failing
    plan = change(made, add=["audit-log"])
    with pytest.raises(InstallError, match="uv boom"):
        apply(made, plan)
    assert {p: (root / p).read_bytes() for p in watched} == before
    assert not list(root.rglob("*.tmp"))
    assert made["db"].list_audit_events()[0]["status"] == "failed"
    pid = made["db"].conn.execute("SELECT id FROM managed_projects").fetchone()[0]
    assert len(made["db"].list_installed_objects(pid)) == 2  # cermin DB tidak berubah


def test_removal_rollback_restores_deleted_files(made):
    root = made["project"]
    made["adapter_obj"] = DjangoAdapter(root, runner=FakeRunner(1, "x"), run_checks=False)
    put_pkg = made["ws_root"]
    from catalog_builder import manifest, put_object

    from radian_kit.core.workspaces import sync_workspace

    put_object(
        put_pkg,
        "ui-with-pkg",
        manifest(
            "official",
            "ui-with-pkg",
            "ui-copy",
            {"copy_files": [{"src": "f", "dest": "u/x.txt"}], "packages": ["libx"]},
        ),
        {"f": "data"},
    )
    sync_workspace(made["db"], "official")
    made["adapter_obj"] = DjangoAdapter(root, runner=FakeRunner(0), run_checks=False)
    apply(made, change(made, add=["ui-with-pkg"]))
    made["adapter_obj"] = DjangoAdapter(root, runner=FakeRunner(1, "gagal cabut"), run_checks=False)
    with pytest.raises(InstallError):
        apply(made, change(made, remove=["ui-with-pkg"]))
    assert (root / "u/x.txt").read_text(encoding="utf-8") == "data"
    assert "ui-with-pkg" in (root / "kit.lock.toml").read_text(encoding="utf-8")


def test_init_failure_removes_created_folder(env):
    a = DjangoAdapter(env["project"], runner=FakeRunner(1, "uv boom"), run_checks=False)
    put = env["ws_root"]
    from catalog_builder import manifest, put_object

    from radian_kit.core.workspaces import sync_workspace

    put_object(put, "needs-pkg", manifest("official", "needs-pkg", "package", {"packages": ["libz"]}))
    sync_workspace(env["db"], "official")
    plan = plan_init(env["db"], env["project"], a, template="@official/django-web", name="Proyek P", add=["needs-pkg"])
    with pytest.raises(InstallError, match="uv boom"):
        Installer(env["db"], a).apply(plan)
    assert not env["project"].exists()
    # folder kosong yang sudah ada dikosongkan kembali, bukan dihapus
    env["project"].mkdir()
    plan = plan_init(env["db"], env["project"], a, template="@official/django-web", name="Proyek P", add=["needs-pkg"])
    with pytest.raises(InstallError):
        Installer(env["db"], a).apply(plan)
    assert env["project"].is_dir() and not any(env["project"].iterdir())


# --- detach, forget, prune -----------------------------------------------------------------------------------


def test_detach_removes_only_kit_files(made):
    root = made["project"]
    removed = detach_project(made["db"], root)
    assert removed == ["kit.yaml", "kit.lock.toml"]
    assert (root / "config/kit_apps.py").is_file() and (root / "manage.py").is_file()
    assert made["db"].conn.execute("SELECT COUNT(*) FROM managed_projects").fetchone()[0] == 0
    with pytest.raises(InstallError, match="bukan proyek radian-kit"):
        detach_project(made["db"], root)


def test_forget_project_keeps_files(made):
    assert forget_project(made["db"], made["project"]) is True
    assert forget_project(made["db"], made["project"]) is False
    assert (made["project"] / "kit.yaml").is_file()
    assert made["db"].list_audit_events() == []


def test_prune_audit(made):
    db = made["db"]
    pid = db.conn.execute("SELECT id FROM managed_projects").fetchone()[0]
    db.conn.execute(
        "INSERT INTO audit_events (project_id, actor, action, status, summary, detail_json, created_at)"
        " VALUES (?, 'cli', 'verify', 'success', 'lama', '{}', '2020-01-01T00:00:00+00:00')",
        (pid,),
    )
    assert prune_audit(db, older_than_days=90) == 1
    assert len(db.list_audit_events()) == 1
    assert prune_audit(db, delete_all=True) == 1
    for kw in ({}, {"older_than_days": 1, "delete_all": True}, {"older_than_days": -1}):
        with pytest.raises(ValueError):
            prune_audit(db, **kw)


# --- verifier -------------------------------------------------------------------------------------------------------


def v(made, **kw):
    return verify_project(made["project"], made["adapter_obj"], db=made["db"], env=kw.pop("env", {}), **kw)


def test_verify_healthy(made):
    r = v(made)
    assert r.health_status == "healthy" and r.ok and r.wiring_ok
    assert set(r.object_status.values()) == {"Siap Dipakai"}
    assert "2 komponen utuh" in r.human_summary
    assert (
        made["db"].conn.execute("SELECT health_status, last_verified_at FROM managed_projects").fetchone()[0]
        == "healthy"
    )
    assert made["db"].list_audit_events()[0]["action"] == "verify"


def test_verify_detects_locally_modified_file_by_name(made):
    (made["project"] / "templates/base.html").write_text("<title>Saya</title>", encoding="utf-8")
    r = v(made)
    assert r.health_status == "modified_local" and r.ok
    assert r.modified_files == ["templates/base.html"]
    assert "templates/base.html" in r.human_summary and "Ada Perubahan Lokal" in r.human_summary
    assert r.object_status["@official/dasa-ui-base@1.0.0"] == "Ada Perubahan Lokal"
    assert made["db"].conn.execute("SELECT health_status FROM managed_projects").fetchone()[0] == "modified_local"


def test_verify_missing_file_and_ejected_ignored(made):
    root = made["project"]
    (root / "templates/cotton/modal.html").unlink()
    r = v(made)
    assert r.health_status == "needs_attention" and r.missing_files == ["templates/cotton/modal.html"]
    lock = (root / "kit.lock.toml").read_text(encoding="utf-8").replace("is_ejected = false", "is_ejected = true")
    (root / "kit.lock.toml").write_text(lock, encoding="utf-8")
    assert v(made).health_status == "healthy"  # file yang dilepas (eject) tidak diperiksa


def test_verify_wiring_drift(made):
    reg = made["project"] / "config/kit_urls.py"
    reg.write_text(reg.read_text(encoding="utf-8").replace("items/", "barang/"), encoding="utf-8")
    r = v(made)
    assert r.health_status == "needs_attention" and not r.wiring_ok
    assert any("Registry tidak sesuai" in i for i in r.issues)
    reg.write_text("kode = 'developer'\n", encoding="utf-8")
    r = v(made)
    assert not r.wiring_ok and any("Wiring" in i for i in r.issues)


def test_verify_env_contract_names_only(made):
    apply(made, change(made, add=["audit-log"]))
    assert v(made).missing_env_keys == ["AUDIT_RETENTION_DAYS"]
    assert v(made).health_status == "needs_attention"
    assert v(made, env={"AUDIT_RETENTION_DAYS": "1"}).missing_env_keys == []
    (made["project"] / ".env").write_text("# komentar\nexport AUDIT_RETENTION_DAYS=nilai-rahasia\n", encoding="utf-8")
    r = v(made)
    assert r.missing_env_keys == [] and r.health_status == "healthy"
    assert "nilai-rahasia" not in json.dumps(r.to_dict())
    assert "nilai-rahasia" not in made["db"].list_audit_events()[0]["detail_json"]


def test_verify_recipe_and_lock_out_of_sync(made):
    kit = made["project"] / "kit.yaml"
    data = yaml.safe_load(kit.read_text(encoding="utf-8"))
    data["objects"].append({"ref": "@official/auth-rbac@1.0.0", "params": {}, "enabled": True})
    kit.write_text(yaml.safe_dump(data), encoding="utf-8")
    r = v(made)
    assert r.health_status == "needs_attention" and any("belum terpasang" in i for i in r.issues)
    data["objects"] = data["objects"][:1]
    kit.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert any("tidak ada di kit.yaml" in i for i in v(made).issues)


def test_verify_edge_states(env, tmp_path):
    a = env["adapter"]()
    assert verify_project(tmp_path / "nope", a).health_status == "missing"
    bare = tmp_path / "bare"
    bare.mkdir()
    r = verify_project(bare, a, env={})
    assert r.health_status == "needs_attention" and "belum dikelola" in r.human_summary
    (bare / "kit.yaml").write_text("project: {name: x}\n", encoding="utf-8")
    assert verify_project(bare, a, env={}).health_status == "needs_attention"
    assert verify_project(bare, a).to_dict()["health_status"] == "needs_attention"
