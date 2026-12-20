from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from radian_kit.cli.main import app

runner = CliRunner()


@pytest.fixture
def invoke(tmp_path):
    db = str(tmp_path / "state.db")

    def run(*args, expect=0):
        result = runner.invoke(app, ["--db", db, *args], env={"COLUMNS": "250"})
        assert result.exit_code == expect, result.output
        return result

    return run


@pytest.fixture
def workspaces(tmp_path, make_object):
    local, official = tmp_path / "L", tmp_path / "O"
    local.mkdir()
    official.mkdir()
    make_object(local, "local", "auth", title="Auth Lokal")
    make_object(
        official,
        "official",
        "auth",
        title="Auth Resmi",
        parameters=[{"name": "allow_signup", "label": "Izinkan Daftar", "type": "bool", "default": True}],
        requires=["@official/dasa-ui-base@>=1.0.0"],
    )
    return local, official


def test_version_and_help(invoke):
    assert "radian-kit 0.1.0" in invoke("--version").output
    out = invoke("--help").output
    for word in ("workspace", "catalog", "new-object"):
        assert word in out


def test_workspace_add_list_sync(invoke, workspaces):
    local, official = workspaces
    assert "Belum ada workspace" in invoke("workspace", "list").output
    out = invoke("workspace", "add", str(local)).output
    assert "@local (Milik Saya) ditambahkan" in out
    assert "1 objek terindeks" in out
    invoke("workspace", "add", str(official), "-n", "official", "--trust", "official", "--no-sync")
    listing = invoke("workspace", "list").output
    assert "@local" in listing
    assert "Resmi" in listing
    out = invoke("workspace", "sync").output
    assert "@local: 1 objek" in out
    assert "@official: 1 objek" in out
    assert "@official: 1 objek" in invoke("workspace", "sync", "@official").output


def test_workspace_errors_exit_code_1(invoke, tmp_path):
    assert "tidak ditemukan" in invoke("workspace", "add", str(tmp_path / "ghost"), expect=1).output
    assert "tidak ditemukan" in invoke("workspace", "sync", "ghost", expect=1).output
    invoke("workspace", "add", str(tmp_path))
    assert "sudah terdaftar" in invoke("workspace", "add", str(tmp_path), expect=1).output


def test_workspace_remove(invoke, tmp_path):
    invoke("workspace", "add", str(tmp_path))
    assert "dihapus" in invoke("workspace", "remove", "local").output
    invoke("workspace", "remove", "local", expect=1)


def test_sync_reports_skipped_invalid_manifest(invoke, tmp_path, make_object):
    make_object(tmp_path, "local", "ok-one")
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "kit-object.yaml").write_text("slug: x\n", encoding="utf-8")
    out = invoke("workspace", "add", str(tmp_path)).output
    assert "1 objek terindeks" in out
    assert "dilewati bad/kit-object.yaml" in out


def test_catalog_search_namespaces_and_labels(invoke, workspaces):
    local, official = workspaces
    invoke("workspace", "add", str(local))
    invoke("workspace", "add", str(official), "-n", "official", "--trust", "official")
    out = invoke("catalog", "search", "auth").output
    for token in ("@local/auth@1.0.0", "@official/auth@1.0.0", "Milik Saya", "Resmi", "Paket Terkelola"):
        assert token in out
    only = invoke("catalog", "search", "auth", "-w", "official").output
    assert "@local/auth" not in only
    assert "Tidak ada objek" in invoke("catalog", "search", "zzzz").output
    assert "Tidak ada objek" in invoke("catalog", "search", "auth", "--stack", "fastapi").output


def test_catalog_search_json_and_bad_type(invoke, workspaces):
    invoke("workspace", "add", str(workspaces[0]))
    data = json.loads(invoke("catalog", "search", "--json").output)
    assert data[0]["ref"] == "@local/auth@1.0.0"
    assert data[0]["trust_label"] == "Milik Saya"
    assert invoke("catalog", "search", "-t", "bogus", expect=2)


def test_catalog_info_human_readable(invoke, workspaces):
    local, official = workspaces
    invoke("workspace", "add", str(local))
    invoke("workspace", "add", str(official), "-n", "official", "--trust", "official")
    out = invoke("catalog", "info", "@official/auth").output
    for token in (
        "Auth Resmi",
        "Resmi",
        "Izinkan Daftar",
        "allow_signup",
        "Membutuhkan: @official/dasa-ui-base@>=1.0.0",
        "Cara pakai",
    ):
        assert token in out
    assert "beberapa workspace" in invoke("catalog", "info", "auth", expect=1).output
    assert "tidak ditemukan" in invoke("catalog", "info", "@official/nope", expect=1).output
    full = json.loads(invoke("catalog", "info", "@local/auth", "--json").output)
    assert full["manifest"]["slug"] == "auth"


def test_catalog_info_markup_in_data_is_not_interpreted(invoke, tmp_path, make_object):
    make_object(tmp_path, "local", "markup", title="[red]Merah[/red]", summary="Ringkasan [bold]tebal[/bold] biasa.")
    invoke("workspace", "add", str(tmp_path))
    assert "[red]Merah[/red]" in invoke("catalog", "search").output
    assert "[bold]tebal[/bold]" in invoke("catalog", "info", "markup").output


def test_new_object_cli_then_sync(invoke, tmp_path):
    invoke("workspace", "add", str(tmp_path))
    out = invoke("new-object", "audit-log", "--type", "package", "--title", "Catatan Audit").output
    assert "Kerangka dibuat" in out
    assert (tmp_path / "audit-log" / "kit-object.yaml").exists()
    assert "1 objek terindeks" in invoke("workspace", "sync", "local").output
    assert "Catatan Audit" in invoke("catalog", "search", "audit").output
    assert "tidak ditimpa" in invoke("new-object", "audit-log", expect=1).output
    assert invoke("new-object", "xyz-abc", "-t", "bogus", expect=2)


def test_new_object_without_workspace(invoke):
    assert "belum terdaftar" in invoke("new-object", "abc-def", expect=1).output
