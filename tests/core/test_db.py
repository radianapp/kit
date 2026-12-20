from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from radian_kit.core import db as dbmod
from radian_kit.core.db import (
    DEFAULT_DB_PATH,
    MIGRATIONS,
    MigrationError,
    SchemaTooNewError,
    StateDB,
    backup_path,
    restore_backup,
)

SHA = "a" * 64


@pytest.fixture
def state(tmp_path):
    with StateDB(tmp_path / "sub" / "state.db") as s:
        yield s


def _project(state: StateDB, root: str = "/p/one") -> int:
    return state.add_managed_project("Portal", root, "@official/django-web@1.0.0")


# --- inisialisasi, WAL, FK -----------------------------------------------------


def test_default_path_is_home_radian_kit():
    assert Path.home() / ".radian-kit" / "state.db" == DEFAULT_DB_PATH


def test_init_creates_parent_dir_tables_and_version(state):
    assert state.path.exists()
    tables = {r["name"] for r in state.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"workspaces", "kit_objects", "managed_projects", "installed_objects", "audit_events"} <= tables
    assert state.schema_version == len(MIGRATIONS)


def test_wal_and_foreign_keys_enabled(state):
    assert state.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert state.conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_wal_and_fk_on_every_reopen(tmp_path):
    p = tmp_path / "state.db"
    StateDB(p).close()
    with StateDB(p) as s:
        assert s.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert s.conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_required_columns_and_indexes(state):
    cols = lambda t: {r["name"] for r in state.conn.execute(f"PRAGMA table_info({t})")}  # noqa: E731
    assert "stack" in cols("managed_projects")
    assert "wiring_snapshot_json" in cols("installed_objects")
    idx = {r["name"] for r in state.conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    assert {"idx_kit_objects_type_slug", "idx_installed_project_ref", "idx_audit_project_time"} <= idx


def test_fresh_db_makes_no_backup(tmp_path):
    p = tmp_path / "state.db"
    with StateDB(p) as s:
        assert s.backup_created is None
    assert not backup_path(p).exists()


def test_reopen_same_version_makes_no_backup(tmp_path):
    p = tmp_path / "state.db"
    StateDB(p).close()
    with StateDB(p) as s:
        assert s.backup_created is None
    assert not backup_path(p).exists()


# --- CRUD ------------------------------------------------------------------------


def test_workspace_crud_and_unique_namespace(state):
    wid = state.add_workspace("local", "Milik Saya", "local", "directory", "/ws")
    assert state.get_workspace("local")["id"] == wid
    assert state.get_workspace("nope") is None
    assert state.get_workspace("local")["last_synced_at"] is None
    state.mark_workspace_synced(wid)
    assert state.get_workspace("local")["last_synced_at"]
    with pytest.raises(sqlite3.IntegrityError):
        state.add_workspace("local", "Dup", "local", "directory", "/x")
    state.delete_workspace(wid)
    assert state.list_workspaces() == []


@pytest.mark.parametrize(("col", "bad"), [("trust_level", "evil"), ("source_type", "ftp")])
def test_workspace_check_constraints(state, col, bad):
    args = {"trust_level": "local", "source_type": "git"}
    args[col] = bad
    with pytest.raises(sqlite3.IntegrityError):
        state.add_workspace("x", "X", args["trust_level"], args["source_type"], "u")


def _obj(state, wid, slug="auth", version="1.0.0", otype="package"):
    return state.add_kit_object(
        wid,
        slug=slug,
        version=version,
        object_type=otype,
        title="T",
        summary="S",
        manifest={"slug": slug},
        manifest_sha256=SHA,
    )


def test_kit_objects_same_slug_in_two_workspaces(state):
    a = state.add_workspace("local", "L", "local", "directory", "/a")
    b = state.add_workspace("official", "O", "official", "git", "https://x/y.git")
    _obj(state, a)
    _obj(state, b)
    assert len(state.find_kit_objects(slug="auth")) == 2
    assert len(state.find_kit_objects(object_type="template")) == 0
    assert json.loads(state.find_kit_objects()[0]["manifest_json"]) == {"slug": "auth"}


def test_kit_object_unique_per_version_and_type_check(state):
    wid = state.add_workspace("local", "L", "local", "directory", "/a")
    _obj(state, wid)
    with pytest.raises(sqlite3.IntegrityError):
        _obj(state, wid)
    _obj(state, wid, version="1.1.0")
    with pytest.raises(sqlite3.IntegrityError):
        _obj(state, wid, slug="other", otype="bogus")


def test_kit_object_requires_existing_workspace(state):
    with pytest.raises(sqlite3.IntegrityError):
        _obj(state, 999)


def test_deleting_workspace_cascades_objects(state):
    wid = state.add_workspace("local", "L", "local", "directory", "/a")
    _obj(state, wid)
    state.delete_workspace(wid)
    assert state.find_kit_objects() == []


def test_managed_project_defaults_and_health(state):
    pid = _project(state)
    row = state.get_managed_project(pid)
    assert row["stack"] == "django"
    assert row["health_status"] == "healthy"
    state.update_project_health(pid, "modified_local")
    row = state.get_managed_project(pid)
    assert row["health_status"] == "modified_local"
    assert row["last_verified_at"]
    with pytest.raises(sqlite3.IntegrityError):
        state.update_project_health(pid, "weird")
    with pytest.raises(sqlite3.IntegrityError):
        _project(state)  # root_path unik


def test_installed_objects_roundtrip(state):
    pid = _project(state)
    state.add_installed_object(
        pid,
        "@official/audit-log",
        "1.2.0",
        files_checksum={"a.txt": SHA},
        wiring_snapshot={"django_apps": ["kit_audit"]},
    )
    (row,) = state.list_installed_objects(pid)
    assert json.loads(row["files_checksum_json"]) == {"a.txt": SHA}
    assert json.loads(row["wiring_snapshot_json"]) == {"django_apps": ["kit_audit"]}
    assert row["is_ejected"] == 0
    state.remove_installed_object(pid, "@official/audit-log")
    assert state.list_installed_objects(pid) == []


def test_installed_object_requires_project(state):
    with pytest.raises(sqlite3.IntegrityError):
        state.add_installed_object(123, "@o/x", "1.0.0")


def test_audit_events_and_ordering(state):
    pid = _project(state)
    state.add_audit_event(actor="cli", action="init", status="success", summary="a", project_id=pid)
    state.add_audit_event(actor="ui", action="add", status="blocked", summary="b", project_id=pid)
    state.add_audit_event(actor="mcp-agent", action="verify", status="failed", summary="ws")
    assert [r["summary"] for r in state.list_audit_events(pid)] == ["b", "a"]
    assert len(state.list_audit_events()) == 3  # termasuk aksi workspace (project_id NULL)


@pytest.mark.parametrize(
    "kwargs",
    [{"actor": "robot"}, {"action": "explode"}, {"status": "maybe"}],
)
def test_audit_check_constraints(state, kwargs):
    base = {"actor": "cli", "action": "add", "status": "success", "summary": "s"}
    with pytest.raises(sqlite3.IntegrityError):
        state.add_audit_event(**{**base, **kwargs})


def test_audit_rejects_secrets(state):
    with pytest.raises(ValueError, match="rahasia"):
        state.add_audit_event(
            actor="cli", action="add", status="success", summary="ok", detail={"token": "ghp_" + "A" * 36}
        )
    with pytest.raises(ValueError, match="rahasia"):
        state.add_audit_event(actor="cli", action="add", status="success", summary="AKIAIOSFODNN7EXAMPLE")
    assert state.list_audit_events() == []


def test_forget_project_cascades_but_keeps_others(state):
    p1, p2 = _project(state, "/p/1"), _project(state, "/p/2")
    for p in (p1, p2):
        state.add_installed_object(p, "@o/x", "1.0.0")
        state.add_audit_event(actor="cli", action="add", status="success", summary="s", project_id=p)
    state.add_audit_event(actor="cli", action="verify", status="success", summary="global")
    state.forget_project(p1)
    assert state.get_managed_project(p1) is None
    assert state.list_installed_objects(p1) == []
    assert state.list_audit_events(p1) == []
    assert len(state.list_installed_objects(p2)) == 1
    assert len(state.list_audit_events()) == 2


def test_transaction_commit_and_rollback(state):
    with state.transaction():
        state.add_workspace("a", "A", "local", "directory", "/a")
    assert len(state.list_workspaces()) == 1
    with pytest.raises(RuntimeError), state.transaction():
        state.add_workspace("b", "B", "local", "directory", "/b")
        raise RuntimeError("boom")
    assert [w["namespace"] for w in state.list_workspaces()] == ["a"]


# --- migrasi user_version + backup .bak -----------------------------------------------

V2 = (2, ("ALTER TABLE workspaces ADD COLUMN notes TEXT",))
V2_BAD = (2, ("ALTER TABLE workspaces ADD COLUMN notes TEXT", "THIS IS NOT SQL"))
MIGRATIONS_V2 = (*MIGRATIONS, V2)


def test_migration_to_v2_makes_backup_and_preserves_data(tmp_path):
    p = tmp_path / "state.db"
    with StateDB(p) as s:
        s.add_workspace("local", "L", "local", "directory", "/a")
        assert s.schema_version == 1
    with StateDB(p, migrations=MIGRATIONS_V2) as s:
        assert s.schema_version == 2
        assert s.backup_created == backup_path(p) == tmp_path / "state.db.bak"
        assert s.get_workspace("local")["notes"] is None
    # backup = snapshot versi lama (v1, tanpa kolom notes)
    bak = sqlite3.connect(backup_path(p))
    try:
        assert bak.execute("PRAGMA user_version").fetchone()[0] == 1
        assert "notes" not in {r[1] for r in bak.execute("PRAGMA table_info(workspaces)")}
        assert bak.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0] == 1
    finally:
        bak.close()


def test_failed_migration_rolls_back_and_backup_restores(tmp_path):
    p = tmp_path / "state.db"
    with StateDB(p) as s:
        s.add_workspace("local", "L", "local", "directory", "/a")
    with pytest.raises(MigrationError, match="versi 2"):
        StateDB(p, migrations=(*MIGRATIONS, V2_BAD))
    # atomik: tetap v1 tanpa kolom notes, data utuh, backup tersedia
    with StateDB(p) as s:
        assert s.schema_version == 1
        assert "notes" not in {r["name"] for r in s.conn.execute("PRAGMA table_info(workspaces)")}
        assert s.get_workspace("local") is not None
    assert backup_path(p).exists()


def test_restore_backup_recovers_pre_migration_state(tmp_path):
    p = tmp_path / "state.db"
    with StateDB(p) as s:
        s.add_workspace("local", "L", "local", "directory", "/a")
    with StateDB(p, migrations=MIGRATIONS_V2) as s:
        s.add_workspace("after", "After", "local", "directory", "/b")
    restore_backup(p)
    with StateDB(p) as s:
        assert s.schema_version == 1
        assert [w["namespace"] for w in s.list_workspaces()] == ["local"]


def test_restore_backup_without_backup_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        restore_backup(tmp_path / "state.db")


def test_second_migration_overwrites_old_backup(tmp_path):
    p = tmp_path / "state.db"
    StateDB(p).close()
    StateDB(p, migrations=MIGRATIONS_V2).close()
    first = backup_path(p).stat().st_size
    v3 = (3, ("ALTER TABLE workspaces ADD COLUMN more TEXT",))
    with StateDB(p, migrations=(*MIGRATIONS_V2, v3)) as s:
        assert s.schema_version == 3
    bak = sqlite3.connect(backup_path(p))
    try:
        assert bak.execute("PRAGMA user_version").fetchone()[0] == 2
    finally:
        bak.close()
    assert first > 0


def test_database_newer_than_app_is_refused(tmp_path):
    p = tmp_path / "state.db"
    StateDB(p, migrations=MIGRATIONS_V2).close()
    with pytest.raises(SchemaTooNewError):
        StateDB(p)  # aplikasi hanya tahu v1
    assert not backup_path(p).exists()


@pytest.mark.parametrize("bad", [((2, ("SELECT 1",)),), ((1, ("SELECT 1",)), (3, ("SELECT 1",)))])
def test_non_sequential_migrations_rejected(tmp_path, bad):
    with pytest.raises(ValueError, match="berurutan"):
        StateDB(tmp_path / "x.db", migrations=bad)


def test_module_exports_default_migrations_start_at_one():
    assert [v for v, _ in dbmod.MIGRATIONS] == [1]
