"""W-031: eject/pin per berkas dan rollback sadar-Git."""

from __future__ import annotations

import hashlib
import subprocess
import tomllib

import pytest
from catalog_builder import manifest, put_object

from radian_kit.core.installer import Installer
from radian_kit.core.lifecycle import LifecycleError, apply_rollback, plan_rollback, set_file_state
from radian_kit.core.planner import plan_change, plan_init, plan_upgrade
from radian_kit.core.verifier import verify_project
from radian_kit.core.workspaces import sync_workspace

MODAL = "@official/modal-crud-htmx"
MODAL_FILE = "templates/cotton/modal.html"
TABLE_FILE = "apps/items/templates/table.html"


def git(root, *args):
    cmd = ["git", "-c", "user.email=t@example.test", "-c", "user.name=Tester", "-c", "core.autocrlf=false", *args]
    out = subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def commit_all(root, msg="snapshot"):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", msg)


@pytest.fixture
def made(env):
    a = env["adapter"]()
    plan = plan_init(env["db"], env["project"], a, template="@official/django-web", name="Portal", add=[MODAL])
    Installer(env["db"], a).apply(plan, actor="ui")
    env["adapter_obj"] = a
    return env


@pytest.fixture
def repo(made):
    """Repo Git di folder induk proyek (proyek = subfolder, seperti backend/ di monorepo), sudah di-commit bersih."""
    git(made["tmp"], "init", "-q")
    commit_all(made["tmp"], "awal")
    return made


def lock(env):
    return tomllib.loads((env["project"] / "kit.lock.toml").read_text(encoding="utf-8"))


def modal_entry(env):
    return next(o for o in lock(env)["objects"] if o["slug"] == "modal-crud-htmx")


def publish_modal_v11(env):
    put_object(
        env["ws_root"],
        "modal-crud-htmx-v11",
        manifest(
            "official",
            "modal-crud-htmx",
            "ui-copy",
            {
                "copy_files": [
                    {"src": "files/modal.html", "dest": "templates/cotton/modal.html"},
                    {"src": "files/table.html", "dest": "apps/[[ app_name ]]/templates/table.html"},
                ],
                "wiring": {"url_includes": [{"prefix": "items/", "module": "apps.items.urls"}]},
            },
            version="1.1.0",
            requires=["@official/dasa-ui-base@>=1.0.0"],
            parameters=[
                {"name": "app_name", "label": "Nama modul", "type": "string", "default": "items"},
                {"name": "dense", "label": "Padat", "type": "bool", "default": False},
            ],
        ),
        {"files/modal.html": "<dialog>v2 [[ app_name ]]</dialog>\n", "files/table.html": "<table>v2</table>\n"},
    )
    assert sync_workspace(env["db"], "official").errors == []


# --- eject / pin --------------------------------------------------------------------------------


def test_eject_object_stops_tracking_and_protects_from_upgrade_and_remove(made):
    res = set_file_state(made["db"], made["project"], MODAL, mode="eject")
    assert res.event_id and modal_entry(made)["is_ejected"] is True
    modal = made["project"] / MODAL_FILE
    modal.write_text("milik saya\n", encoding="utf-8")
    assert verify_project(made["project"], made["adapter_obj"]).modified_files == []  # tidak dilacak lagi
    publish_modal_v11(made)
    up = plan_upgrade(made["db"], made["project"], made["adapter_obj"])
    assert {f.action for f in up.adds[0].files} == {"keep"}  # semua berkas dilepas: tidak ada yang ditimpa
    rm = plan_change(made["db"], made["project"], made["adapter_obj"], remove=[MODAL])
    assert all(f.action == "keep" for f in rm.removals[0].files)
    row = made["db"].conn.execute("SELECT is_ejected FROM installed_objects WHERE object_ref = ?", (MODAL,)).fetchone()
    assert row[0] == 1


def test_eject_single_file_only_affects_that_file(made):
    set_file_state(made["db"], made["project"], MODAL, mode="eject", files=[MODAL_FILE])
    files = {f["path"]: f.get("is_ejected", False) for f in modal_entry(made)["files"]}
    assert files == {MODAL_FILE: True, TABLE_FILE: False}
    assert modal_entry(made).get("is_ejected", False) is False


def test_pin_keeps_file_at_current_version_until_unpinned(made):
    set_file_state(made["db"], made["project"], MODAL, mode="pin", files=[MODAL_FILE])
    entry = modal_entry(made)
    pinned = {f["path"]: f.get("is_pinned", False) for f in entry["files"]}
    assert pinned == {MODAL_FILE: True, TABLE_FILE: False}
    publish_modal_v11(made)
    up = plan_upgrade(made["db"], made["project"], made["adapter_obj"])
    acts = {f.dest: (f.action, f.reason) for f in up.adds[0].files}
    assert acts[MODAL_FILE][0] == "keep" and "pin" in acts[MODAL_FILE][1]
    assert acts[TABLE_FILE][0] == "update"
    Installer(made["db"], made["adapter_obj"]).apply(up, actor="cli")
    assert "v2" not in (made["project"] / MODAL_FILE).read_text(encoding="utf-8")  # tertahan
    assert next(f for f in modal_entry(made)["files"] if f["path"] == MODAL_FILE)["is_pinned"] is True  # flag bertahan
    set_file_state(made["db"], made["project"], MODAL, mode="unpin", files=[MODAL_FILE])
    again = plan_upgrade(made["db"], made["project"], made["adapter_obj"])
    assert again.adds == []  # versi sudah 1.1.0; berkas tertahan tidak otomatis diperbarui
    assert "is_pinned" not in " ".join(
        f"{k}" for f in modal_entry(made)["files"] for k in f if f["path"] == MODAL_FILE
    )  # False tidak ditulis ke lockfile


def test_pin_is_idempotent_validates_input_and_conflicts_with_eject(made):
    set_file_state(made["db"], made["project"], MODAL, mode="pin")
    events = made["db"].conn.execute("SELECT COUNT(*) FROM audit_events WHERE action = 'eject'").fetchone()[0]
    again = set_file_state(made["db"], made["project"], MODAL, mode="pin")
    assert again.event_id is None and "Tidak ada perubahan" in again.summary
    assert made["db"].conn.execute("SELECT COUNT(*) FROM audit_events WHERE action = 'eject'").fetchone()[0] == events
    with pytest.raises(LifecycleError, match="bukan milik"):
        set_file_state(made["db"], made["project"], MODAL, mode="pin", files=["tidak/ada.txt"])
    with pytest.raises(LifecycleError, match="tidak terpasang"):
        set_file_state(made["db"], made["project"], "@official/audit-log", mode="pin")
    set_file_state(made["db"], made["project"], MODAL, mode="eject")
    with pytest.raises(LifecycleError, match="dilepas"):
        set_file_state(made["db"], made["project"], MODAL, mode="pin")


# --- rollback -----------------------------------------------------------------------------------


def test_rollback_reverts_last_add_and_restores_state(repo):
    env = repo
    proj = env["project"]
    before = {p: p.read_bytes() for p in proj.rglob("*") if p.is_file()}
    plan = plan_change(env["db"], proj, env["adapter_obj"], add=["@official/auth-rbac"])
    Installer(env["db"], env["adapter_obj"]).apply(plan, actor="cli")
    assert "kit_auth" in (proj / "config/kit_apps.py").read_text(encoding="utf-8")
    rb = plan_rollback(env["db"], proj)
    assert rb.ok and rb.action == "add" and "config/kit_apps.py" in rb.restore
    res = apply_rollback(env["db"], proj, rb)
    assert res.event_id
    assert before == {p: p.read_bytes() for p in proj.rglob("*") if p.is_file()}  # identik dengan sebelum operasi
    assert verify_project(proj, env["adapter_obj"]).health_status == "healthy"
    db = env["db"]
    pid = db.conn.execute("SELECT id FROM managed_projects").fetchone()[0]
    assert "@official/auth-rbac" not in {r["object_ref"] for r in db.list_installed_objects(pid)}
    adds = db.conn.execute("SELECT status FROM audit_events WHERE action = 'add' ORDER BY id").fetchall()
    assert adds[-1]["status"] == "rolled_back"
    nxt = plan_rollback(env["db"], proj)
    assert nxt.action != "add"  # operasi yang sudah dikembalikan tidak dipilih lagi


def test_rollback_reverts_upgrade_file_contents(repo):
    env = repo
    proj = env["project"]
    publish_modal_v11(env)
    commit_all(env["tmp"], "katalog baru")  # katalog ada di luar proyek; commit tetap bersih
    up = plan_upgrade(env["db"], proj, env["adapter_obj"])
    Installer(env["db"], env["adapter_obj"]).apply(up, actor="cli")
    assert "v2" in (proj / MODAL_FILE).read_text(encoding="utf-8")
    rb = plan_rollback(env["db"], proj)
    assert rb.ok and rb.action == "upgrade"
    apply_rollback(env["db"], proj, rb)
    assert "v2" not in (proj / MODAL_FILE).read_text(encoding="utf-8")
    assert modal_entry(env)["version"] == "1.0.0"


def test_rollback_blocked_when_tree_was_dirty_before_operation(repo):
    env = repo
    (env["project"] / "catatan.txt").write_text("belum di-commit\n", encoding="utf-8")
    plan = plan_change(env["db"], env["project"], env["adapter_obj"], add=["@official/auth-rbac"])
    Installer(env["db"], env["adapter_obj"]).apply(plan, actor="cli")
    rb = plan_rollback(env["db"], env["project"])
    assert not rb.ok and "tidak bersih" in rb.human_summary


def test_rollback_blocked_when_touched_file_changed_then_force(repo):
    env = repo
    proj = env["project"]
    plan = plan_change(env["db"], proj, env["adapter_obj"], add=["@official/auth-rbac"])
    Installer(env["db"], env["adapter_obj"]).apply(plan, actor="cli")
    apps = proj / "config/kit_apps.py"
    apps.write_text(apps.read_text(encoding="utf-8") + "# edit saya\n", encoding="utf-8")
    rb = plan_rollback(env["db"], proj)
    assert not rb.ok and "config/kit_apps.py" in rb.human_summary
    forced = plan_rollback(env["db"], proj, force=True)
    assert forced.ok
    apply_rollback(env["db"], proj, forced)
    assert "kit_auth" not in apps.read_text(encoding="utf-8")


def test_rollback_without_git_is_refused_with_reason(made):
    plan = plan_change(made["db"], made["project"], made["adapter_obj"], add=["@official/auth-rbac"])
    Installer(made["db"], made["adapter_obj"]).apply(plan, actor="cli")
    rb = plan_rollback(made["db"], made["project"])
    assert not rb.ok and "Git" in rb.human_summary
    with pytest.raises(LifecycleError):
        apply_rollback(made["db"], made["project"], rb)


def test_rollback_of_pin_restores_lock(repo):
    env = repo
    proj = env["project"]
    set_file_state(env["db"], proj, MODAL, mode="pin")
    assert any(f.get("is_pinned") for f in modal_entry(env)["files"])
    rb = plan_rollback(env["db"], proj)
    assert rb.ok and rb.action == "eject" and rb.restore == ["kit.lock.toml"]
    apply_rollback(env["db"], proj, rb)
    assert not any(f.get("is_pinned") for f in modal_entry(env)["files"])


def test_init_cannot_be_rolled_back(repo):
    env = repo
    row = env["db"].conn.execute("SELECT id FROM audit_events WHERE action = 'init'").fetchone()
    assert row  # operasi terakhir adalah init
    rb = plan_rollback(env["db"], env["project"])
    assert not rb.ok and "init" in rb.human_summary


def test_sha_helper_sanity():
    assert hashlib.sha256(b"x").hexdigest()
