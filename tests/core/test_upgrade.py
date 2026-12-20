"""W-030: upgrade objek terpasang dengan pre-flight kompatibilitas dan perlindungan berkas yang diubah pengguna."""

from __future__ import annotations

import hashlib
import tomllib

import pytest
from catalog_builder import manifest, put_object

from radian_kit.core.installer import Installer, InstallError
from radian_kit.core.planner import plan_change, plan_init, plan_upgrade
from radian_kit.core.workspaces import sync_workspace

MODAL = "@official/modal-crud-htmx"
BASE = "@official/dasa-ui-base"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def made(env):
    a = env["adapter"]()
    plan = plan_init(env["db"], env["project"], a, template="@official/django-web", name="Portal", add=[MODAL])
    Installer(env["db"], a).apply(plan, actor="ui")
    env["adapter_obj"] = a
    return env


def publish_modal_v11(env, *, requires=None, runtime=None, prefix="items2/"):
    """Versi 1.1.0: modal.html berubah, table.html dihapus, file baru, prefix URL berubah."""
    extra = {"version": "1.1.0", "requires": requires or ["@official/dasa-ui-base@>=1.0.0"]}
    if runtime:
        extra["compatibility"] = {"stack": "django", "runtime": runtime}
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
                    {"src": "files/extra.html", "dest": "templates/cotton/extra.html"},
                ],
                "wiring": {"url_includes": [{"prefix": prefix, "module": "apps.items.urls"}]},
            },
            parameters=[
                {"name": "app_name", "label": "Nama modul", "type": "string", "default": "items"},
                {"name": "dense", "label": "Padat", "type": "bool", "default": False},
            ],
            **extra,
        ),
        {
            "files/modal.html": "<dialog>v2 [[ app_name ]] dense=[[ dense ]]</dialog>\n",
            "files/extra.html": "<p>baru</p>\n",
        },
    )
    assert sync_workspace(env["db"], "official").errors == []


def upgrade(env, **kw):
    return plan_upgrade(env["db"], env["project"], env["adapter_obj"], **kw)


def lock(env):
    return tomllib.loads((env["project"] / "kit.lock.toml").read_text(encoding="utf-8"))


def test_nothing_to_upgrade_is_a_noop_plan(made):
    plan = upgrade(made)
    assert plan.ok and not plan.adds and "terbaru" in plan.human_summary


def test_upgrade_updates_untouched_files_adds_new_and_removes_dropped(made):
    publish_modal_v11(made)
    proj = made["project"]
    plan = upgrade(made, refs=[MODAL])
    assert plan.ok and plan.is_upgrade
    actions = {f.dest: f.action for f in plan.adds[0].files}
    assert actions == {
        "templates/cotton/modal.html": "update",
        "templates/cotton/extra.html": "create",
        "apps/items/templates/table.html": "delete",
    }
    assert "v2" in plan.diff and "-<dialog>" in plan.diff  # diff nyata lama -> baru
    result = Installer(made["db"], made["adapter_obj"]).apply(plan, actor="cli")
    assert result.status == "ok"
    assert "v2 items" in (proj / "templates/cotton/modal.html").read_text(encoding="utf-8")
    assert (proj / "templates/cotton/extra.html").is_file()
    assert not (proj / "apps/items/templates/table.html").exists()
    entry = next(o for o in lock(made)["objects"] if o["slug"] == "modal-crud-htmx")
    assert entry["version"] == "1.1.0"
    paths = {f["path"]: f["sha256"] for f in entry["files"]}
    assert set(paths) == {"templates/cotton/modal.html", "templates/cotton/extra.html"}
    assert paths["templates/cotton/modal.html"] == sha(proj / "templates/cotton/modal.html")
    urls = (proj / "config/kit_urls.py").read_text(encoding="utf-8")
    assert "items2/" in urls and '"items/"' not in urls  # wiring lama dicabut, baru dipasang
    row = made["db"].conn.execute("SELECT action, status FROM audit_events ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(row) == ("upgrade", "success")
    assert upgrade(made, refs=[MODAL]).adds == []  # idempoten: sudah terbaru


def test_locally_modified_file_is_kept_not_overwritten(made):
    publish_modal_v11(made)
    proj = made["project"]
    modal = proj / "templates/cotton/modal.html"
    original_sha = sha(modal)
    modal.write_text("<dialog>punya saya</dialog>\n", encoding="utf-8")
    plan = upgrade(made)
    actions = {f.dest: (f.action, f.reason) for f in plan.adds[0].files}
    assert actions["templates/cotton/modal.html"][0] == "keep"
    assert "templates/cotton/modal.html" in plan.human_summary and plan.next_steps
    Installer(made["db"], made["adapter_obj"]).apply(plan, actor="cli")
    assert modal.read_text(encoding="utf-8") == "<dialog>punya saya</dialog>\n"
    entry = next(o for o in lock(made)["objects"] if o["slug"] == "modal-crud-htmx")
    locked_sha = next(f["sha256"] for f in entry["files"] if f["path"] == "templates/cotton/modal.html")
    assert locked_sha == original_sha  # tetap terdeteksi 'diubah lokal' oleh verify


def test_preflight_blocks_incompatible_runtime(made):
    publish_modal_v11(made, runtime={"django": ">=99"})
    plan = upgrade(made)
    assert not plan.ok and any(c.kind == "runtime_incompatible" for c in plan.conflicts)
    with pytest.raises(InstallError):
        Installer(made["db"], made["adapter_obj"]).apply(plan, actor="cli")


def test_preflight_blocks_unmet_requirement(made):
    publish_modal_v11(made, requires=["@official/dasa-ui-base@>=9.0.0"])
    plan = upgrade(made)
    assert not plan.ok and any(c.kind == "version_mismatch" for c in plan.conflicts)


def test_stale_plan_is_rejected(made):
    publish_modal_v11(made)
    plan = upgrade(made)
    (made["project"] / "templates/cotton/modal.html").write_text("berubah setelah rencana\n", encoding="utf-8")
    with pytest.raises(InstallError, match="kedaluwarsa"):
        Installer(made["db"], made["adapter_obj"]).apply(plan, actor="cli")


def test_unknown_ref_and_unmanaged_project_are_errors(made):
    from radian_kit.core.planner import PlanError

    with pytest.raises(PlanError, match="tidak terpasang"):
        upgrade(made, refs=["@official/audit-log"])


def test_add_still_refuses_different_version_and_points_to_upgrade(made):
    publish_modal_v11(made)
    plan = plan_change(made["db"], made["project"], made["adapter_obj"], add=[f"{MODAL}@1.1.0"])
    assert not plan.ok and any("upgrade" in c.message for c in plan.conflicts)
