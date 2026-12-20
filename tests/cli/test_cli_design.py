from __future__ import annotations

import json

import pytest
from catalog_builder import manifest, put_object
from test_cli_project import cli, init  # noqa: F401  (fixture & helper dipakai ulang)

UI = {"copy_files": [{"src": "files/x.html", "dest": "templates/x.html"}]}


@pytest.fixture
def dcli(cli):  # noqa: F811
    """Katalog @official + objek ``tokens-ui`` bertoken desain; proyek sudah di-init dengan objek itu."""
    ws = cli.tmp / "ws"
    put_object(
        ws,
        "tokens-ui",
        manifest(
            "official",
            "tokens-ui",
            "ui-copy",
            UI,
            design_md={"path": "D.md", "tokens": {"color": {"primary": "#1d4ed8"}, "do": ["Pakai token"]}},
        ),
        {"files/x.html": "x\n", "D.md": "# Panduan\n\nIsi.\n"},
    )
    cli("workspace", "sync", "official")
    init(cli, "--add", "tokens-ui")
    return cli


def test_design_search_lists_only_objects_with_design(dcli):
    out = dcli("design", "search").output
    assert "@official/tokens-ui@1.0.0" in out and "modal-crud-htmx" not in out
    data = json.loads(dcli("design", "search", "tokens", "--json").output)
    assert [d["ref"] for d in data] == ["@official/tokens-ui@1.0.0"]
    assert "Tidak ada objek" in dcli("design", "search", "zzz-tidak-ada").output


def test_design_sync_then_unchanged(dcli):
    out = dcli("design", "sync", "-p", str(dcli.root)).output
    assert "dibuat" in out and "@official/tokens-ui@1.0.0" in out
    text = (dcli.root / "DESIGN.md").read_text(encoding="utf-8")
    assert "`primary`" in text and "#### Panduan" in text
    assert "sudah mutakhir" in dcli("design", "sync", "-p", str(dcli.root)).output


def test_design_sync_dry_run_and_json(dcli):
    out = json.loads(dcli("design", "sync", "-p", str(dcli.root), "--dry-run", "--json").output)
    assert out["action"] == "created" and out["dry_run"] is True and not (dcli.root / "DESIGN.md").exists()


def test_design_sync_blocked_by_manual_edit_exit_1(dcli):
    dcli("design", "sync", "-p", str(dcli.root))
    p = dcli.root / "DESIGN.md"
    p.write_text(p.read_text(encoding="utf-8").replace("#1d4ed8", "#000000"), encoding="utf-8")
    assert "diubah manual" in dcli("design", "sync", "-p", str(dcli.root), expect=1).output
    dcli("design", "sync", "-p", str(dcli.root), "--force")


def test_design_pull_adds_object_without_installing(dcli):
    put_object(
        dcli.tmp / "ws",
        "brand-pack",
        manifest("official", "brand-pack", "ui-copy", UI, design_md={"tokens": {"typography": {"h1": "Inter 32"}}}),
        {"files/x.html": "b\n"},
    )
    dcli("workspace", "sync", "official")
    out = dcli("design", "pull", "@official/brand-pack", "-p", str(dcli.root)).output
    assert "brand-pack" in out
    assert "Inter 32" in (dcli.root / "DESIGN.md").read_text(encoding="utf-8")
    assert "brand-pack" not in (dcli.root / "kit.yaml").read_text(encoding="utf-8")
    dcli("design", "pull", "@official/hantu", "-p", str(dcli.root), expect=1)


def test_design_export_stdout_file_and_refs(dcli):
    out = dcli("design", "export", "-p", str(dcli.root)).output
    assert "# DESIGN.md — Portal" in out and not (dcli.root / "DESIGN.md").exists()  # tidak mengubah proyek
    target = dcli.tmp / "out" / "DESIGN.md"
    dcli("design", "export", "--ref", "tokens-ui", "--name", "Demo", "-o", str(target))
    assert "# DESIGN.md — Demo" in target.read_text(encoding="utf-8")
    dcli("design", "export", "--ref", "@official/hantu", expect=1)


def test_design_commands_fail_outside_project(dcli, tmp_path):
    assert "bukan proyek radian-kit" in dcli("design", "sync", "-p", str(tmp_path), expect=1).output
