from __future__ import annotations

import yaml


def test_empty_state_lists_no_projects(client):
    assert client.get("/api/projects") == (200, {"projects": []})


def test_catalog_search_filters_and_labels(client):
    s, d = client.get("/api/catalog")
    slugs = {o["slug"] for o in d["objects"]}
    assert s == 200 and {"django-web", "dasa-ui-base", "modal-crud-htmx", "auth-rbac", "audit-log"} <= slugs
    modal = next(o for o in d["objects"] if o["slug"] == "modal-crud-htmx")
    assert modal["trust_label"] == "Resmi" and modal["edit_label"] and modal["tab"] == "Halaman UI"
    assert [p["name"] for p in modal["parameters"]] == ["app_name", "dense"]
    _, d2 = client.get("/api/catalog?q=audit")
    assert [o["slug"] for o in d2["objects"]] == ["audit-log"]
    _, d3 = client.get("/api/catalog?workspace=community")
    assert d3["objects"] == []
    _, d4 = client.get("/api/catalog?category=Tidak%20Ada")
    assert d4["objects"] == []


def test_presets_only_when_all_slugs_available(client):
    _, d = client.get("/api/presets")
    ids = {p["id"]: p for p in d["presets"]}
    assert ids["crud-cepat"]["refs"] == ["@official/dasa-ui-base", "@official/modal-crud-htmx"]
    assert ids["portal-internal"]["refs"] == ["@official/dasa-ui-base", "@official/auth-rbac", "@official/audit-log"]


def test_init_preview_apply_flow_and_recipe_sync(client):
    s, plan = client.post(
        "/api/projects/init",
        {"path": str(client.tmp / "proj"), "template": "@official/django-web", "add": ["@official/dasa-ui-base"]},
    )
    assert s == 200 and plan["status"] == "ok" and plan["plan_id"].startswith("plan-") and plan["diff"]
    assert not (client.tmp / "proj").exists()  # pratinjau tidak menulis apa pun
    s, res = client.post("/api/apply", {"plan_id": plan["plan_id"]})
    assert s == 200 and res["status"] == "ok" and res["project_id"] and "radian-kit verify" in res["agent_command"]
    pid = res["project_id"]
    _, projects = client.get("/api/projects")
    p = projects["projects"][0]
    assert p["name"] == "proj" and p["objects"] == 1 and p["health_label"] == "Siap Dipakai"
    _, recipe = client.get(f"/api/projects/{pid}/recipe")
    assert recipe["managed"] and [o["ref"] for o in recipe["objects"]] == ["@official/dasa-ui-base@1.0.0"]
    # rencana sekali pakai
    s, again = client.post("/api/apply", {"plan_id": plan["plan_id"]})
    assert s == 409 and again["error"]["code"] == "unknown_plan"


def test_apply_rejects_unknown_or_missing_plan_id(client):
    s, body = client.post("/api/apply", {"plan_id": "plan-palsu"})
    assert s == 409 and "tidak dikenal" in body["error"]["message"]
    assert client.post("/api/apply", {})[0] == 400


def test_change_plan_modal_states_and_two_way_sync_with_kit_yaml(client):
    pid = client.make_project("@official/dasa-ui-base")
    s, empty = client.post(f"/api/projects/{pid}/plan", {"add": [], "remove": []})
    assert s == 200 and empty["empty"] is True
    s, plan = client.post(
        f"/api/projects/{pid}/plan", {"add": ["@official/modal-crud-htmx"], "params": {"app_name": "orders"}}
    )
    assert plan["status"] == "ok" and any("orders" in f for f in plan["files_to_add"])
    assert plan["community_warning"] == ""
    assert client.post(f"/api/projects/{pid}/apply", {"plan_id": plan["plan_id"]})[0] == 200
    kit = yaml.safe_load((client.tmp / "proj" / "kit.yaml").read_text(encoding="utf-8"))
    assert [o["ref"] for o in kit["objects"]][-1].startswith("@official/modal-crud-htmx@")
    # dibaca ulang dari kit.yaml (perubahan lewat CLI juga akan terlihat)
    _, recipe = client.get(f"/api/projects/{pid}/recipe")
    assert len(recipe["objects"]) == 2
    s, rm = client.post(f"/api/projects/{pid}/plan", {"remove": ["@official/modal-crud-htmx"]})
    assert s == 200 and rm["files_to_remove"]


def test_blocked_plan_reports_missing_dependency_and_cannot_apply(client):
    pid = client.make_project()
    s, plan = client.post(f"/api/projects/{pid}/plan", {"add": ["@official/audit-log"], "remove": []})
    assert s == 200 and plan["status"] == "ok"  # prasyarat auth-rbac ditambah otomatis
    s, bad = client.post(f"/api/projects/{pid}/plan", {"add": ["@official/ghost"]})
    assert s == 200 and bad["status"] == "blocked" and bad["missing_deps"]
    s, res = client.post("/api/apply", {"plan_id": bad["plan_id"]})
    assert s == 409 and "diblokir" in res["error"]["message"]


def test_community_workspace_warning(client):
    from catalog_builder import build_catalog

    from radian_kit.core.db import StateDB
    from radian_kit.core.workspaces import add_workspace, sync_workspace

    pid = client.make_project()
    ws2 = build_catalog(client.tmp / "ws2", ns="komunitas")
    with StateDB(client.db_path) as db:
        add_workspace(db, str(ws2), namespace="komunitas", trust_level="community")
        sync_workspace(db, "komunitas")
    s, plan = client.post(f"/api/projects/{pid}/plan", {"add": ["@komunitas/auth-rbac"]})
    assert s == 200 and "Komunitas" in plan["community_warning"]


def test_verify_health_audit_and_empty_state(client):
    pid = client.make_project("@official/dasa-ui-base")
    s, v = client.post(f"/api/projects/{pid}/verify")
    assert s == 200 and v["health_status"] == "healthy" and v["health_label"] == "Siap Dipakai" and not v["empty"]
    (client.tmp / "proj" / "templates" / "base.html").write_text("diubah", encoding="utf-8")
    _, v2 = client.post(f"/api/projects/{pid}/verify")
    assert v2["health_label"] == "Sudah diubah lokal"
    _, audit = client.get(f"/api/projects/{pid}/audit")
    assert {e["actor"] for e in audit["events"]} == {"ui"} and audit["events"][0]["action"] in {"verify", "init"}


def test_missing_folder_is_friendly_and_can_be_forgotten(client):
    import shutil

    pid = client.make_project()
    shutil.rmtree(client.tmp / "proj")
    _, projects = client.get("/api/projects")
    assert (
        projects["projects"][0]["health"] == "missing"
        and projects["projects"][0]["health_label"] == "Folder tidak ditemukan"
    )
    s, body = client.post(f"/api/projects/{pid}/verify")
    assert s == 409 and "Folder proyek tidak ditemukan" in body["error"]["message"]
    assert client.post(f"/api/projects/{pid}/forget")[0] == 200
    assert client.get("/api/projects")[1]["projects"] == []
    assert client.post(f"/api/projects/{pid}/forget")[0] == 404


def test_design_preview_and_missing_design(client):
    s, body = client.get("/api/catalog/design?ref=@official/dasa-ui-base")
    assert s == 409 and "design_md" in body["error"]["message"]
    assert client.get("/api/catalog/design")[0] == 400


def test_design_preview_with_tokens(client):
    from catalog_builder import manifest, put_object

    put_object(
        client.ws,
        "tema",
        manifest(
            "official",
            "tema",
            "ui-copy",
            {"copy_files": [{"src": "files/a", "dest": "a.html"}]},
            design_md={"tokens": {"color": {"primary": "#123456"}}},
        ),
        {"files/a": "x"},
    )
    assert client.post("/api/workspaces/official/sync")[1]["added"] == 1
    s, d = client.get("/api/catalog/design?ref=tema")
    assert s == 200 and "#123456" in d["markdown"]
    assert next(o for o in client.get("/api/catalog")[1]["objects"] if o["slug"] == "tema")["has_design"] is True


def test_workspaces_list_sync_add_and_mcp_config(client):
    _, d = client.get("/api/workspaces")
    w = d["workspaces"][0]
    assert w["namespace"] == "official" and w["trust_label"] == "Resmi" and w["objects"] >= 5
    s, r = client.post("/api/workspaces/official/sync")
    assert s == 200 and r["indexed"] >= 5 and r["errors"] == []
    assert client.post("/api/workspaces/hantu/sync")[0] == 409
    s, r = client.post("/api/workspaces", {"source": str(client.tmp / "tidak-ada")})
    assert s == 409 and "tidak ditemukan" in r["error"]["message"]
    s, cfg = client.get("/api/mcp-config")
    assert cfg["mcpServers"]["radian-kit"]["args"] == ["mcp"]


def test_init_into_nonempty_folder_is_blocked_with_message(client):
    target = client.tmp / "isi"
    target.mkdir()
    (target / "manage.py").write_text("a", encoding="utf-8")
    s, body = client.post("/api/projects/init", {"path": str(target), "template": "@official/django-web"})
    assert s == 409 and "adopsi belum didukung" in body["error"]["message"]


def test_init_into_blueprint_folder_keeps_readme(client):
    target = client.tmp / "blueprint"
    (target / "docs").mkdir(parents=True)
    (target / "README.md").write_text("# Blueprint\n", encoding="utf-8")
    (target / "docs" / "02-PRD.md").write_text("# PRD\n", encoding="utf-8")
    s, body = client.post("/api/projects/init", {"path": str(target), "template": "@official/django-web"})
    assert s == 200 and body["status"] == "ok" and body["files_kept"] == ["README.md"]
    assert "Dipertahankan" in body["human_summary"]


def test_preset_crud_via_api(client):
    s, d = client.post(
        "/api/presets",
        {
            "id": "nata",
            "title": "Nata",
            "summary": "x",
            "template": "django-web",
            "slugs": ["dasa-ui-base", "auth-rbac"],
        },
    )
    assert s == 200
    nata = {p["id"]: p for p in d["presets"]}["nata"]
    assert nata["template"] == "@official/django-web" and nata["refs"] == [
        "@official/dasa-ui-base",
        "@official/auth-rbac",
    ]
    assert not nata["builtin"]
    s, d = client.post("/api/presets", {"id": "Bad Id", "title": "x"})
    assert s == 400
    s, d = client.post("/api/presets/nata/delete", {})
    assert s == 200 and "nata" not in {p["id"] for p in d["presets"]}
    s, _ = client.post("/api/presets/crud-cepat/delete", {})
    assert s == 404  # bawaan tidak dapat dihapus


def test_presets_missing_listed_when_catalog_lacks_components(client):
    _, d = client.get("/api/presets")
    assert "django" in d["missing"] and "django" not in {p["id"] for p in d["presets"]}


def test_object_detail_lists_files_not_contents_and_how_to_edit(client):
    s, d = client.get("/api/catalog/object?ref=%40official%2Fmodal-crud-htmx")
    assert s == 200 and d["object_id"] == "@official/modal-crud-htmx"
    assert d["folder"].endswith("modal-crud-htmx") and d["manifest_file"].endswith("kit-object.yaml")
    assert all(set(f) == {"src", "dest"} for f in d["files"])  # nama berkas saja, bukan isi kode
    assert "@local" in d["how_to_edit"] and isinstance(d["requires"], list)
    assert d["has_migrations"] is False


def test_object_detail_unknown_ref_is_404_and_requires_ref(client):
    assert client.get("/api/catalog/object?ref=%40official%2Ftidak-ada")[0] == 404
    assert client.get("/api/catalog/object")[0] == 400


def test_workspaces_expose_folder_path_for_directory_sources(client):
    _, d = client.get("/api/workspaces")
    w = d["workspaces"][0]
    assert w["namespace"] == "official" and w["path"] == w["source"] and w["objects"] >= 4


def test_ping_returns_stable_boot_id_and_requires_session(client):
    s1, a = client.get("/api/ping")
    s2, b = client.get("/api/ping")
    assert s1 == s2 == 200 and a["boot"] == b["boot"] and len(a["boot"]) >= 8
    assert client.call("GET", "/api/ping", auth=False)[0] in (401, 403)
