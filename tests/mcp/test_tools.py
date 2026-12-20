from __future__ import annotations

import yaml

MODAL = "@official/modal-crud-htmx"


def plan(env, *add, remove=(), **extra):
    data, err = env.tool("plan_project", project_path=str(env.project), add=list(add), remove=list(remove), **extra)
    return data, err


def test_search_objects_filters_and_ai_hint(env):
    data, err = env.tool("search_objects", query="audit")
    refs = {i["ref"] for i in data["items"]}
    assert not err and data["status"] == "ok" and refs == {"@official/audit-log@1.0.0", "@komunitas/audit-log@1.0.0"}
    item = data["items"][0]
    assert {"ref", "title", "summary", "type", "trust_level", "requires", "ai_hint"} <= set(item) and item[
        "ai_hint"
    ] == "Hint."
    only = env.tool("search_objects", workspace="komunitas", type="package")[0]["items"]
    assert only and all(i["trust_level"] == "community" and i["type"] == "package" for i in only)
    assert env.tool("search_objects", category="Tidak Ada")[0]["items"] == []
    bad, err = env.tool("search_objects", type="rm")
    assert err and bad["status"] == "error"


def test_get_object_info_contract(env):
    d, _ = env.tool("get_object_info", ref="@official/audit-log")
    assert d["status"] == "ok" and d["requires"] == ["@official/auth-rbac@>=1.0.0"]
    assert d["env_contract"][0]["key"] == "AUDIT_RETENTION_DAYS" and d["ai_hint"] == "Hint." and d["quick_start"]
    assert {"parameters", "conflicts", "has_design_md"} <= set(d)
    missing, err = env.tool("get_object_info", ref="@official/hantu")
    assert err and "tidak ditemukan" in missing["human_summary"]
    assert env.tool("get_object_info")[1] is True


def test_apply_rejects_mutation_without_valid_plan_id(made):
    before = (made.project / "kit.yaml").read_bytes()
    d, err = made.tool("apply_project", project_path=str(made.project))
    assert d["status"] == "blocked" and "plan_id" in d["human_summary"] and not err
    d, _ = made.tool("apply_project", project_path=str(made.project), plan_id="plan-palsu")
    assert d["status"] == "blocked" and "tidak dikenal" in d["human_summary"]
    assert (made.project / "kit.yaml").read_bytes() == before


def test_plan_is_read_only_then_apply_with_plan_id(made):
    snap = {p: p.read_bytes() for p in made.project.rglob("*") if p.is_file()}
    p, err = plan(made, MODAL, params={"app_name": "orders"})
    assert not err and p["status"] == "ok" and p["plan_id"].startswith("plan-")
    assert {"missing_deps", "conflicts", "files_to_add", "wiring_changes", "needs_migration"} <= set(p)
    assert any("orders" in f for f in p["files_to_add"]) and p["requires_community_approval"] is False
    assert snap == {q: q.read_bytes() for q in made.project.rglob("*") if q.is_file()}  # dry-run murni
    a, err = made.tool("apply_project", project_path=str(made.project), plan_id=p["plan_id"])
    assert not err and a["status"] == "ok" and a["lockfile_updated"] is True and a["agents_md"] == "created"
    kit = yaml.safe_load((made.project / "kit.yaml").read_text(encoding="utf-8"))
    assert kit["objects"][-1]["ref"].startswith("@official/modal-crud-htmx@")
    again, _ = made.tool("apply_project", project_path=str(made.project), plan_id=p["plan_id"])
    assert again["status"] == "blocked"  # plan_id sekali pakai


def test_apply_records_audit_as_mcp_agent_and_syncs_agents_md(made):
    p, _ = plan(made, MODAL)
    made.tool("apply_project", project_path=str(made.project), plan_id=p["plan_id"])
    text = (made.project / "AGENTS.md").read_text(encoding="utf-8")
    assert "plan_project" in text and "apply_project" in text and "verify_project" in text and "search_objects" in text
    from radian_kit.core.db import StateDB

    with StateDB(made.db_path) as db:
        assert db.list_audit_events()[0]["actor"] == "mcp-agent"


def test_blocked_plan_cannot_be_applied(made):
    p, _ = plan(made, "@official/ghost")
    assert p["status"] == "blocked" and p["missing_deps"]
    a, _ = made.tool("apply_project", project_path=str(made.project), plan_id=p["plan_id"])
    assert a["status"] == "blocked" and "diblokir" in a["human_summary"]


def test_community_objects_need_explicit_approval(made):
    p, _ = plan(made, "@komunitas/auth-rbac")
    assert (
        p["status"] == "ok"
        and p["requires_community_approval"]
        and p["community_objects"] == ["@komunitas/auth-rbac@1.0.0"]
    )
    a, _ = made.tool("apply_project", project_path=str(made.project), plan_id=p["plan_id"])
    assert a["status"] == "blocked" and "Komunitas" in a["human_summary"]
    a2, _ = made.tool("apply_project", project_path=str(made.project), plan_id=p["plan_id"], approve_community=True)
    assert a2["status"] == "ok"
    bad, err = made.tool("apply_project", project_path=str(made.project), plan_id="x", approve_community="ya")
    assert err and "true/false" in bad["human_summary"]


def test_plan_id_is_bound_to_its_project(made, tmp_path):
    p, _ = plan(made, MODAL)
    other = tmp_path / "lain"
    other.mkdir()
    a, err = made.tool("apply_project", project_path=str(other), plan_id=p["plan_id"])
    assert err or a["status"] in {"error", "blocked"}


def test_project_path_validation_and_unmanaged(env, tmp_path):
    d, err = env.tool("plan_project", project_path=str(tmp_path / "tidak-ada"), add=[MODAL])
    assert err and "tidak ditemukan" in d["human_summary"]
    (tmp_path / "kosong").mkdir()
    d, err = env.tool("verify_project", project_path=str(tmp_path / "kosong"))
    assert err and "bukan proyek radian-kit" in d["human_summary"]
    assert env.tool("verify_project")[1] is True
    d, err = env.tool("plan_project", project_path=str(tmp_path / "kosong"))
    assert err and "minimal satu ref" in d["human_summary"]


def test_argument_validation(made):
    assert made.tool("plan_project", project_path=str(made.project), add="bukan-daftar")[1] is True
    assert made.tool("plan_project", project_path=str(made.project), add=[MODAL], params=[1])[1] is True
    assert made.tool("plan_project", project_path=123)[1] is True
    assert made.tool("get_design_md")[1] is True  # butuh project_path atau ref
    assert made.tool("get_design_md", ref="x", project_path="y")[1] is True
    reply = made.rpc("tools/call", {"name": "search_objects", "arguments": "bukan-objek"})["result"]
    assert reply["isError"] is True


def test_mcp_disabled_in_kit_yaml_blocks_project_tools(made):
    path = made.project / "kit.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["ai"] = {"sync_agents_md": True, "mcp_enabled": False}
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    d, err = made.tool("verify_project", project_path=str(made.project))
    assert d["status"] == "blocked" and not err and "dimatikan" in d["human_summary"]


def test_verify_project_reports_health(made):
    d, err = made.tool("verify_project", project_path=str(made.project))
    assert not err and d["status"] == "ok" and d["health_status"] == "healthy" and d["wiring_ok"] is True
    assert d["modified_files"] == [] and d["missing_env_keys"] == []
    (made.project / "templates" / "base.html").write_text("diubah", encoding="utf-8")
    d2, _ = made.tool("verify_project", project_path=str(made.project))
    assert d2["health_status"] == "modified_local" and d2["modified_files"] == ["templates/base.html"]


def test_get_design_md_modes(made):
    from catalog_builder import manifest, put_object

    put_object(
        made.tmp / "ws",
        "tema",
        manifest(
            "official",
            "tema",
            "ui-copy",
            {"copy_files": [{"src": "files/a", "dest": "t.html"}]},
            design_md={"tokens": {"color": {"primary": "#123456"}}},
        ),
        {"files/a": "x"},
    )
    from radian_kit.core.db import StateDB
    from radian_kit.core.workspaces import sync_workspace

    with StateDB(made.db_path) as db:
        sync_workspace(db, "official")
    ref, err = made.tool("get_design_md", ref="@official/tema")
    assert not err and ref["source"] == "catalog" and "#123456" in ref["markdown"]
    gen, _ = made.tool("get_design_md", project_path=str(made.project))
    assert gen["source"] == "generated" and gen["problems"] == []
    from radian_kit.core import design_md as dm

    with StateDB(made.db_path) as db:
        p, _ = plan(made, "@official/tema")
        made.tool("apply_project", project_path=str(made.project), plan_id=p["plan_id"])
        dm.sync_project(db, made.project)
    proj, _ = made.tool("get_design_md", project_path=str(made.project))
    assert proj["source"] == "project" and "#123456" in proj["markdown"] and proj["problems"] == []
    nodesign, err = made.tool("get_design_md", ref="@official/auth-rbac")
    assert err and "design_md" in nodesign["human_summary"]


def test_unknown_tool_via_registry_call(made):
    from radian_kit.core.db import StateDB

    with StateDB(made.db_path) as db:
        assert made.server.tools.call(db, "bash", {})["status"] == "error"


def test_plan_project_can_plan_and_apply_upgrade(made):
    from catalog_builder import manifest, put_object

    from radian_kit.core.db import StateDB
    from radian_kit.core.workspaces import sync_workspace

    put_object(
        made.tmp / "ws",
        "dasa-ui-base-v11",
        manifest(
            "official",
            "dasa-ui-base",
            "ui-copy",
            {"copy_files": [{"src": "files/base.html", "dest": "templates/base.html"}]},
            version="1.1.0",
            parameters=[{"name": "brand", "label": "Merek", "type": "string", "default": "Aplikasi"}],
        ),
        {"files/base.html": "<title>[[ brand ]] v1.1</title>\n"},
    )
    with StateDB(made.db_path) as db:
        assert sync_workspace(db, "official").errors == []
    mixed, err = made.tool("plan_project", project_path=str(made.project), add=[MODAL], upgrade_all=True)
    assert err and "terpisah" in mixed["human_summary"]
    p, err = made.tool("plan_project", project_path=str(made.project), upgrade_all=True)
    assert not err and p["status"] == "ok" and "Upgrade" in p["human_summary"]
    a, err = made.tool("apply_project", project_path=str(made.project), plan_id=p["plan_id"])
    assert not err and a["status"] == "ok"
    assert "v1.1" in (made.project / "templates" / "base.html").read_text(encoding="utf-8")
