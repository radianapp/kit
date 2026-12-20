from __future__ import annotations

import pytest
import yaml
from typer.testing import CliRunner

from radian_kit.cli.main import app
from radian_kit.core import agents_sync as ag
from radian_kit.core import design_md as dm
from radian_kit.core.db import StateDB


def test_creates_block_with_rules_and_no_design(made):
    r = ag.sync_agents_md(made.project)
    text = (made.project / "AGENTS.md").read_text(encoding="utf-8")
    assert r.action == "created" and text.startswith(ag.BEGIN) and text.rstrip().endswith(ag.END)
    for needle in ("search_objects", "plan_project", "apply_project", "verify_project", "kit_apps.py", "migrate"):
        assert needle in text
    assert "belum memiliki `DESIGN.md`" in text


def test_idempotent_and_preserves_user_text(made):
    ag.sync_agents_md(made.project)
    path = made.project / "AGENTS.md"
    path.write_text("# Aturan Tim\n\n" + path.read_text(encoding="utf-8") + "\nCatatan penutup.\n", encoding="utf-8")
    assert ag.sync_agents_md(made.project).action == "unchanged"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Aturan Tim") and text.rstrip().endswith("Catatan penutup.")
    path.write_text(text.replace("verify_project", "XXX", 1), encoding="utf-8")
    assert ag.sync_agents_md(made.project).action == "updated" and "verify_project" in path.read_text(encoding="utf-8")
    assert text.startswith("# Aturan Tim")


def test_appends_block_to_existing_file_without_markers(made):
    (made.project / "AGENTS.md").write_text("# Punya saya\nIsi.\n", encoding="utf-8")
    assert ag.sync_agents_md(made.project).action == "updated"
    text = (made.project / "AGENTS.md").read_text(encoding="utf-8")
    assert text.startswith("# Punya saya\nIsi.\n\n" + ag.BEGIN)


def test_broken_markers_refused_and_file_untouched(made):
    path = made.project / "AGENTS.md"
    path.write_text(f"x\n{ag.BEGIN}\nmati\n", encoding="utf-8")
    with pytest.raises(ag.AgentsSyncError, match="rusak"):
        ag.sync_agents_md(made.project)
    assert path.read_text(encoding="utf-8") == f"x\n{ag.BEGIN}\nmati\n"
    assert ag.is_current(made.project) is False


def test_embeds_latest_design_md_trace(made):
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
    from radian_kit.core.installer import Installer
    from radian_kit.core.planner import plan_change
    from radian_kit.core.workspaces import sync_workspace

    with StateDB(made.db_path) as db:
        sync_workspace(db, "official")
        a = made.adapter()
        Installer(db, a).apply(plan_change(db, made.project, a, add=["tema"]), actor="cli")
        ag.sync_agents_md(made.project)
        assert ag.is_current(made.project)
        before = (made.project / "AGENTS.md").read_text(encoding="utf-8")
        res = dm.sync_project(db, made.project)
    assert "belum memiliki" in before
    assert ag.is_current(made.project) is False  # DESIGN.md berubah -> AGENTS.md basi
    ag.sync_agents_md(made.project)
    after = (made.project / "AGENTS.md").read_text(encoding="utf-8")
    assert res.sha256 in after and "@official/tema@1.0.0" in after and "get_design_md" in after
    assert ag.is_current(made.project)


def test_respects_disabled_flag_and_force_dry_run(made):
    path = made.project / "kit.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["ai"] = {"sync_agents_md": False, "mcp_enabled": True}
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert ag.sync_agents_md(made.project).action == "disabled" and not (made.project / "AGENTS.md").exists()
    assert ag.sync_agents_md(made.project, force=True, dry_run=True).action == "created"
    assert not (made.project / "AGENTS.md").exists()
    assert ag.sync_agents_md(made.project, force=True).action == "created"


def test_not_managed_project(tmp_path):
    with pytest.raises(ag.AgentsSyncError, match="bukan proyek radian-kit"):
        ag.sync_agents_md(tmp_path)


def test_cli_agents_sync_and_mcp_stdio(made):
    runner = CliRunner()
    base = ["--db", str(made.db_path)]
    r = runner.invoke(app, [*base, "agents", "sync", "-p", str(made.project)])
    assert r.exit_code == 0 and "dibuat" in r.output
    assert "sudah mutakhir" in runner.invoke(app, [*base, "agents", "sync", "-p", str(made.project)]).output
    bad = runner.invoke(app, [*base, "agents", "sync", "-p", str(made.project.parent / "x")])
    # Rich mematahkan baris sesuai lebar terminal (path tmp Linux panjang): bandingkan teks yang dinormalisasi spasi.
    assert bad.exit_code == 1 and "bukan proyek radian-kit" in " ".join(bad.output.split())
    r = runner.invoke(
        app,
        [*base, "mcp"],
        input='{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n{"jsonrpc":"2.0","id":2,"method":"ping"}\n',
    )
    lines = [x for x in r.output.splitlines() if x.startswith("{")]
    assert r.exit_code == 0 and len(lines) == 2 and '"search_objects"' in lines[0]
