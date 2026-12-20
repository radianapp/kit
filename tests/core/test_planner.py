from __future__ import annotations

import pytest
from catalog_builder import manifest, put_object

from radian_kit.core.planner import (
    PlanError,
    compute_plan_id,
    load_project_state,
    plan_change,
    plan_init,
    resolve_params,
    slugify,
)

MODAL = "@official/modal-crud-htmx"


def init_plan(env, **kw):
    kw.setdefault("template", "@official/django-web")
    kw.setdefault("name", "Portal")
    return plan_init(env["db"], env["project"], env["adapter"](), **kw)


# --- parameter -------------------------------------------------------------------------------


def _m(*params):
    return {
        "parameters": [
            {"name": n, "label": n.title(), "type": t, "required": r, "default": d, "choices": c}
            for n, t, r, d, c in params
        ]
    }


def test_resolve_params_defaults_override_and_coercion():
    m = _m(
        ("name", "string", False, "x", []),
        ("on", "bool", False, False, []),
        ("n", "int", False, 3, []),
        ("c", "choice", False, "a", ["a", "b"]),
    )
    assert resolve_params(m, {}) == {"name": "x", "on": False, "n": 3, "c": "a"}
    assert resolve_params(m, {"on": "Ya", "n": "7", "c": "b", "name": "Y"}) == {
        "name": "Y",
        "on": True,
        "n": 7,
        "c": "b",
    }
    assert resolve_params(m, {"on": "off"})["on"] is False


@pytest.mark.parametrize(
    ("supplied", "msg"),
    [
        ({"on": "mungkin"}, "true/false"),
        ({"n": "abc"}, "bilangan bulat"),
        ({"c": "z"}, "salah satu dari"),
        ({}, "wajib"),
    ],
)
def test_resolve_params_errors(supplied, msg):
    m = _m(
        ("on", "bool", False, None, []),
        ("n", "int", False, None, []),
        ("c", "choice", False, None, ["a"]),
        ("must", "string", True, None, []),
    )
    with pytest.raises(PlanError, match=msg):
        resolve_params(m, {"must": "ok", **supplied} if msg != "wajib" else supplied)


def test_slugify():
    assert slugify("Portal Inventaris!") == "portal-inventaris"
    assert slugify("???") == "project"


# --- init -------------------------------------------------------------------------------------


def test_init_plan_contents(env):
    plan = init_plan(env, add=[MODAL], params={"app_name": "inventory", "dense": "true"})
    assert plan.ok and plan.kind == "init" and plan.plan_id.startswith("plan-")
    assert [o.slug for o in plan.adds] == ["dasa-ui-base", "modal-crud-htmx"]
    assert plan.adds[0].auto_added and not plan.adds[1].auto_added
    assert plan.files_to_add[: len(plan.template.files)] == list(plan.template.files)
    assert "apps/inventory/templates/table.html" in plan.files_to_add
    assert plan.rendered["templates/cotton/modal.html"] == b"<dialog>inventory dense=true</dialog>\n"
    # [[ ]] diganti, tetapi sintaks Django {{ }} dibiarkan
    assert plan.rendered["templates/base.html"] == b"<title>Aplikasi</title>\n{{ django_var }}\n"
    assert "Membuat proyek 'Portal'" in plan.human_summary and "prasyarat otomatis" in plan.human_summary
    assert plan.wiring_changes.paths == ("config/kit_urls.py",)
    assert 'path("items/", include("apps.items.urls"))' in plan.diff
    assert "+<table></table>" in plan.diff
    assert not env["project"].exists()  # planner tidak menulis apa pun


def test_plan_id_deterministic_and_sensitive(env):
    a = init_plan(env, add=[MODAL], params={"app_name": "inventory"})
    b = init_plan(env, add=[MODAL], params={"app_name": "inventory"})
    c = init_plan(env, add=[MODAL], params={"app_name": "stok"})
    d = init_plan(env, add=[MODAL, "auth-rbac"], params={"app_name": "inventory"})
    assert a.plan_id == b.plan_id == compute_plan_id(a)
    assert len({a.plan_id, c.plan_id, d.plan_id}) == 3
    assert [x for x in a.warnings] == []


def test_unknown_param_warns(env):
    plan = init_plan(env, add=[MODAL], params={"typo_param": "1"})
    assert plan.ok and any("typo_param" in w for w in plan.warnings)


def test_init_without_objects_and_answers(env):
    plan = init_plan(env, answers={"project_name": "Halo"})
    assert plan.ok and not plan.adds and plan.template.answers == {"project_name": "Halo"}
    assert "README.md" in plan.template.files and "config/kit_apps.py" in plan.template.files


def test_init_errors(env, add_object):
    env["project"].mkdir()
    (env["project"] / "manage.py").write_text("hi", encoding="utf-8")
    with pytest.raises(PlanError, match="adopsi belum didukung"):
        init_plan(env)
    (env["project"] / "manage.py").unlink()  # folder kosong boleh
    assert init_plan(env).ok
    with pytest.raises(PlanError, match="bukan Template Utama"):
        init_plan(env, template="@official/auth-rbac")
    with pytest.raises(PlanError, match="tidak ditemukan"):
        init_plan(env, template="@official/ghost")
    add_object(
        "fast-tpl",
        "template",
        {"copier_source": "./template"},
        compatibility={"stack": "fastapi"},
        files={"template/a": "x"},
    )
    with pytest.raises(PlanError, match="stack 'fastapi'"):
        init_plan(env, template="@official/fast-tpl")


@pytest.mark.parametrize("src", ["../outside", "/abs/path", "https://evil.example/x.git", "gh:org/repo"])
def test_init_rejects_copier_source_escape(env, add_object, src):
    add_object("evil-tpl", "template", {"copier_source": src})
    with pytest.raises(PlanError, match="copier_source"):
        init_plan(env, template="@official/evil-tpl")


def test_init_rejects_missing_template_dir(env, add_object):
    add_object("empty-tpl", "template", {"copier_source": "./nope"})
    with pytest.raises(PlanError, match="tidak ditemukan"):
        init_plan(env, template="@official/empty-tpl")


def test_copier_tasks_are_blocked(env, add_object):
    add_object(
        "task-tpl",
        "template",
        {"copier_source": "./template"},
        files={"template/copier.yml": "_tasks:\n  - 'echo pwned > pwned.txt'\n", "template/a.txt": "x"},
    )
    with pytest.raises(PlanError, match="Copier gagal"):
        init_plan(env, template="@official/task-tpl")


# --- file Copy-Own: keamanan --------------------------------------------------------------------


def _ui(add_object, slug, dest, files=None, **extra):
    add_object(
        slug,
        "ui-copy",
        {"copy_files": [{"src": "files/a.txt", "dest": dest}]},
        files=files or {"files/a.txt": "isi"},
        **extra,
    )


@pytest.mark.parametrize("value", ["../../outside", "C:\\x", "C:/x", "..\\..\\x", "x:stream"])
def test_param_cannot_smuggle_path_traversal_in_dest(env, add_object, value):
    _ui(
        add_object,
        "param-dest",
        "apps/[[ dir_name ]]/a.txt",
        parameters=[{"name": "dir_name", "label": "D", "type": "string", "default": "ok"}],
    )
    plan = init_plan(env, add=["param-dest"], params={"dir_name": value})
    assert not plan.ok and plan.conflicts[0].kind == "invalid_object"
    assert not plan.rendered


@pytest.mark.parametrize(
    "dest",
    [
        "kit.yaml",
        "kit.lock.toml",
        "config/kit_apps.py",
        "config/kit_urls.py",
        "config/kit_middleware.py",
        ".env",
        "cfg/.env.local",
        ".git/hooks/pre-commit",
    ],
)
def test_reserved_and_secret_destinations_refused(env, add_object, dest):
    _ui(add_object, "bad-dest", dest)
    plan = init_plan(env, add=["bad-dest"])
    assert not plan.ok and plan.conflicts[0].kind == "invalid_object"


def test_missing_placeholder_param_and_src_escape(env, add_object):
    _ui(add_object, "placeholder-obj", "a.txt", files={"files/a.txt": "halo [[ tak_ada ]]"})
    plan = init_plan(env, add=["placeholder-obj"])
    assert not plan.ok and "tak_ada" in plan.conflicts[0].message
    add_object("src-missing", "ui-copy", {"copy_files": [{"src": "files/none.txt", "dest": "a.txt"}]})
    assert not init_plan(env, add=["src-missing"]).ok


def test_two_objects_writing_same_destination(env, add_object):
    _ui(add_object, "one", "same.txt")
    _ui(add_object, "two", "same.txt")
    plan = init_plan(env, add=["one", "two"])
    assert not plan.ok and "juga ditulis oleh" in plan.conflicts[0].message


def test_binary_files_copied_verbatim(env, add_object):
    from catalog_builder import put_object  # noqa: F401

    _ui(add_object, "bin", "img/logo.bin", files={"files/a.txt": "x"})
    (env["ws_root"] / "bin" / "files" / "a.txt").write_bytes(b"\xff\xfe[[ x ]]\x00")
    from radian_kit.core.workspaces import sync_workspace

    sync_workspace(env["db"], "official")
    plan = init_plan(env, add=["bin"])
    assert plan.ok and plan.rendered["img/logo.bin"] == b"\xff\xfe[[ x ]]\x00"


def test_dest_normalised_and_brace_style_supported(env, add_object):
    _ui(
        add_object,
        "brace",
        "./apps//{{ num }}/a.txt",
        parameters=[{"name": "num", "label": "N", "type": "string", "default": "z"}],
    )
    plan = init_plan(env, add=["brace"])
    assert plan.ok and "apps/z/a.txt" in plan.rendered


# --- change: add / remove ----------------------------------------------------------------------------


@pytest.fixture
def managed(env):
    from radian_kit.core.installer import Installer

    a = env["adapter"]()
    plan = plan_init(env["db"], env["project"], a, template="@official/django-web", name="Portal", add=[MODAL])
    Installer(env["db"], a).apply(plan)
    return env


def test_plan_change_requires_managed_project_and_work(env, tmp_path):
    with pytest.raises(PlanError, match="bukan proyek radian-kit"):
        plan_change(env["db"], tmp_path, env["adapter"](), add=["auth-rbac"])


def test_plan_change_no_objects(managed):
    with pytest.raises(PlanError, match="Tidak ada objek"):
        plan_change(managed["db"], managed["project"], managed["adapter"]())


def test_add_plan_for_managed_project(managed):
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), add=["audit-log"])
    assert plan.ok and plan.kind == "change"
    assert [o.slug for o in plan.adds] == ["auth-rbac", "audit-log"]
    assert plan.packages_add == ["django-allauth>=65", "django-auditlog"] and plan.packages_dev_add == ["pytest-django"]
    assert plan.needs_migration and "manage.py migrate" in plan.next_steps[0]
    assert plan.env_keys == ["AUDIT_RETENTION_DAYS"]
    d = plan.to_dict()
    assert d["status"] == "ok" and d["needs_migration"] and "config/kit_apps.py" in d["wiring_changes"]


def test_combined_wiring_diff_is_accurate_for_multiple_objects(managed):
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), add=["audit-log"])
    after = {c.path: c.after for c in plan.wiring_changes.changes}
    apps = after["config/kit_apps.py"]
    assert apps.index("kit_auth") < apps.index("kit_audit")  # kedua objek tercermin di satu hasil akhir
    assert 'path("audit/"' in after["config/kit_urls.py"] and 'path("items/"' in after["config/kit_urls.py"]


def test_blocked_plan_reports_reasons(managed):
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), add=["@official/ghost", "django-web"])
    assert not plan.ok and plan.missing_deps and plan.conflicts
    assert "TIDAK BISA" in plan.human_summary and "BENTROK" in plan.human_summary
    assert plan.to_dict()["status"] == "blocked"


def test_existing_file_with_different_content_blocks(managed):
    (managed["project"] / "templates").mkdir(exist_ok=True)
    (managed["project"] / "templates" / "x.html").write_text("punya saya", encoding="utf-8")
    from radian_kit.core.workspaces import sync_workspace

    put_object(
        managed["ws_root"],
        "clash",
        manifest("official", "clash", "ui-copy", {"copy_files": [{"src": "files/a", "dest": "templates/x.html"}]}),
        {"files/a": "kit"},
    )
    sync_workspace(managed["db"], "official")
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), add=["clash"])
    assert not plan.ok and "tidak ditimpa" in plan.conflicts[0].message
    (managed["project"] / "templates" / "x.html").write_text("kit", encoding="utf-8")
    ok = plan_change(managed["db"], managed["project"], managed["adapter"](), add=["clash"])
    assert ok.ok and ok.adds[0].files[0].action == "unchanged"


def test_remove_plan_keeps_modified_files(managed):
    state = load_project_state(managed["project"])
    assert state.managed
    (managed["project"] / "apps/items/templates/table.html").write_text("diubah", encoding="utf-8")
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), remove=[MODAL])
    assert plan.ok
    actions = {f.dest: f.action for f in plan.removals[0].files}
    assert actions == {"templates/cotton/modal.html": "delete", "apps/items/templates/table.html": "keep"}
    assert plan.files_to_remove == ["templates/cotton/modal.html"]
    assert any("sudah diubah lokal" in s for s in plan.next_steps)
    assert plan.wiring_changes.paths == ("config/kit_urls.py",)


def test_remove_blocked_when_required_and_add_remove_same(managed):
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), remove=["dasa-ui-base"])
    assert not plan.ok and plan.conflicts[0].kind == "required_by"
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), add=["auth-rbac"], remove=["auth-rbac"])
    assert not plan.ok
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), remove=["ghost"])
    assert not plan.ok and "tidak terpasang" in plan.missing_deps[0]


def test_shared_packages_not_removed(managed):
    from radian_kit.core.installer import Installer

    put_object(
        managed["ws_root"], "pkg-a", manifest("official", "pkg-a", "package", {"packages": ["shared-lib>=1", "only-a"]})
    )
    put_object(managed["ws_root"], "pkg-b", manifest("official", "pkg-b", "package", {"packages": ["shared-lib"]}))
    from radian_kit.core.workspaces import sync_workspace

    sync_workspace(managed["db"], "official")
    a = managed["adapter"]()
    Installer(managed["db"], a).apply(plan_change(managed["db"], managed["project"], a, add=["pkg-a", "pkg-b"]))
    plan = plan_change(managed["db"], managed["project"], a, remove=["pkg-a"])
    assert plan.packages_remove == ["only-a"]
    assert "Mencabut paket: only-a" in plan.human_summary


def test_removal_when_catalog_manifest_vanished_warns(managed):
    from radian_kit.core.workspaces import remove_workspace

    remove_workspace(managed["db"], "official")
    plan = plan_change(managed["db"], managed["project"], managed["adapter"](), remove=[MODAL])
    assert plan.ok and any("tidak ada di katalog" in w for w in plan.warnings)


def test_load_project_state_invalid_files(tmp_path):
    (tmp_path / "kit.yaml").write_text("project: {name: x}\n", encoding="utf-8")
    with pytest.raises(PlanError, match="tidak valid"):
        load_project_state(tmp_path)


def test_src_escape_is_rejected_already_by_manifest_validation(env):
    from catalog_builder import manifest, put_object

    from radian_kit.core.workspaces import sync_workspace

    put_object(
        env["ws_root"],
        "src-escape",
        manifest("official", "src-escape", "ui-copy", {"copy_files": [{"src": "files/../../x.txt", "dest": "a.txt"}]}),
    )
    report = sync_workspace(env["db"], "official")
    assert any("traversal" in msg for _, msg in report.errors)
    assert not init_plan(env, add=["src-escape"]).ok


def test_invalid_project_name_is_plan_error(env):
    with pytest.raises(PlanError, match="Nama proyek"):
        init_plan(env, name="P")
