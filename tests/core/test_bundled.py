"""W-036: katalog @official bawaan paket: lokasi, pendaftaran otomatis, pembaruan, dan penghormatan pada pengguna."""

from __future__ import annotations

import json

import pytest
from catalog_builder import build_catalog, manifest, put_object
from typer.testing import CliRunner

from radian_kit.cli.main import app
from radian_kit.core import bundled
from radian_kit.core import workspaces as ws
from radian_kit.core.db import StateDB

runner = CliRunner()


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    monkeypatch.delenv(bundled.DISABLE_ENV, raising=False)  # fixture autouse tests/conftest.py mematikannya
    folder = build_catalog(tmp_path / "bundle")
    monkeypatch.setattr(bundled, "bundled_catalog_dir", lambda: folder)
    return folder


@pytest.fixture
def db(tmp_path):
    with StateDB(tmp_path / "home" / "state.db") as d:
        yield d


def slugs(db):
    return {r["slug"] for r in db.find_kit_objects()}


def test_first_run_registers_official_from_bundle_and_indexes_objects(db, catalog):
    assert bundled.ensure_official_workspace(db) == "added"
    row = db.get_workspace("official")
    assert row["trust_level"] == "official" and row["source_type"] == "directory" and row["source_uri"] == str(catalog)
    assert {"django-web", "dasa-ui-base", "audit-log"} <= slugs(db)
    saved = json.loads((db.path.with_name("bundled.json")).read_text(encoding="utf-8"))
    assert saved["version"] == bundled.__version__ and saved["opted_out"] is False


def test_second_run_is_a_noop(db, catalog):
    bundled.ensure_official_workspace(db)
    assert bundled.ensure_official_workspace(db) is None


def test_new_package_version_updates_the_index(db, catalog, monkeypatch):
    bundled.ensure_official_workspace(db)
    put_object(
        catalog,
        "komponen-baru",
        manifest("official", "komponen-baru", "ui-copy", {"copy_files": [{"src": "files/a.txt", "dest": "a.txt"}]}),
        {"files/a.txt": "x\n"},
    )
    monkeypatch.setattr(bundled, "__version__", "9.9.9")
    assert bundled.ensure_official_workspace(db) == "updated"
    assert "komponen-baru" in slugs(db)
    assert json.loads(bundled.state_file(db).read_text(encoding="utf-8"))["version"] == "9.9.9"


def test_moved_package_location_is_followed(db, catalog, monkeypatch, tmp_path):
    bundled.ensure_official_workspace(db)
    moved = tmp_path / "pindah" / "official"
    moved.parent.mkdir()
    catalog.rename(moved)
    monkeypatch.setattr(bundled, "bundled_catalog_dir", lambda: moved)
    assert bundled.ensure_official_workspace(db) == "updated"
    assert db.get_workspace("official")["source_uri"] == str(moved)


def test_user_registered_official_workspace_is_never_overwritten(db, catalog, tmp_path):
    mine = build_catalog(tmp_path / "punya-saya")
    ws.add_workspace(db, str(mine), namespace="official", trust_level="official")
    assert bundled.ensure_official_workspace(db) is None
    assert db.get_workspace("official")["source_uri"] == str(mine.resolve())


def test_removing_official_opts_out_until_restored(db, catalog):
    bundled.ensure_official_workspace(db)
    ws.remove_workspace(db, "official")
    assert bundled.read_state(db).opted_out
    assert bundled.ensure_official_workspace(db) is None and db.get_workspace("official") is None
    assert bundled.ensure_official_workspace(db, force=True) == "added"
    assert not bundled.read_state(db).opted_out and slugs(db)


def test_env_switch_disables_auto_registration(db, catalog, monkeypatch):
    monkeypatch.setenv(bundled.DISABLE_ENV, "off")
    assert bundled.ensure_official_workspace(db) is None and db.get_workspace("official") is None


def test_missing_bundle_is_silent(db, monkeypatch):
    monkeypatch.delenv(bundled.DISABLE_ENV, raising=False)
    monkeypatch.setattr(bundled, "bundled_catalog_dir", lambda: None)
    assert bundled.ensure_official_workspace(db) is None


def test_corrupt_state_file_is_tolerated(db, catalog):
    bundled.state_file(db).parent.mkdir(parents=True, exist_ok=True)
    bundled.state_file(db).write_text("{bukan json", encoding="utf-8")
    assert bundled.ensure_official_workspace(db) == "added"


def test_dev_tree_resolves_to_repo_catalog():
    found = bundled.bundled_catalog_dir()
    assert found is not None and found.name == "official" and (found / "django-web" / "kit-object.yaml").is_file()


def test_packaged_copy_is_used_when_not_in_a_repo(tmp_path, monkeypatch):
    """Instalasi wheel: tidak ada pyproject.toml di sebelah paket, katalog ada di radian_kit/_catalog/official."""
    site = tmp_path / "site-packages"
    packaged = site / "radian_kit" / "_catalog" / "official"
    packaged.mkdir(parents=True)
    (site / "radian_kit" / "core").mkdir()
    fake_file = site / "radian_kit" / "core" / "bundled.py"
    fake_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(bundled, "__file__", str(fake_file))
    assert bundled.bundled_catalog_dir().resolve() == packaged.resolve()


def _cli(tmp_path, *args, expect=0):
    result = runner.invoke(app, ["--db", str(tmp_path / "state.db"), *args], env={"COLUMNS": "200", "NO_COLOR": "1"})
    assert result.exit_code == expect, result.output
    return result


def test_cli_lists_official_automatically_and_restore_command_works(tmp_path, catalog):
    out = _cli(tmp_path, "workspace", "list").output
    assert "official" in out
    _cli(tmp_path, "workspace", "remove", "official")
    assert "official" not in _cli(tmp_path, "workspace", "list").output
    restored = _cli(tmp_path, "workspace", "restore-official").output
    assert "didaftarkan" in restored and "official" in _cli(tmp_path, "workspace", "list").output
    assert "sudah terdaftar" in _cli(tmp_path, "workspace", "restore-official").output


def test_cli_restore_fails_cleanly_without_bundle(tmp_path, monkeypatch):
    monkeypatch.delenv(bundled.DISABLE_ENV, raising=False)
    monkeypatch.setattr(bundled, "bundled_catalog_dir", lambda: None)
    out = _cli(tmp_path, "workspace", "restore-official", expect=1).output
    assert "tidak ditemukan" in out
