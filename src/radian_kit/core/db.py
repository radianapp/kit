"""Penyimpanan lokal SQLite ``~/.radian-kit/state.db`` (docs/06-DATABASE-DESIGN.md).

- ``PRAGMA journal_mode=WAL`` dan ``PRAGMA foreign_keys=ON`` pada setiap koneksi.
- Skema berversi lewat ``PRAGMA user_version``; migrasi berjalan atomik dan, pada database
  yang sudah ada, didahului salinan ``state.db.bak``.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from radian_kit.core.schemas import SECRET_LIKE_RE

DEFAULT_DB_PATH = Path.home() / ".radian-kit" / "state.db"

#: Setiap entri = (versi tujuan, daftar pernyataan SQL). Versi harus berurutan dari 1.
Migration = tuple[int, Sequence[str]]

_V1: tuple[str, ...] = (
    """CREATE TABLE workspaces (
        id INTEGER PRIMARY KEY,
        namespace TEXT NOT NULL UNIQUE,
        display_name TEXT NOT NULL,
        trust_level TEXT NOT NULL CHECK (trust_level IN ('local', 'official', 'community')),
        source_type TEXT NOT NULL CHECK (source_type IN ('directory', 'git')),
        source_uri TEXT NOT NULL,
        last_synced_at TEXT
    )""",
    """CREATE TABLE kit_objects (
        id INTEGER PRIMARY KEY,
        workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        slug TEXT NOT NULL,
        version TEXT NOT NULL,
        object_type TEXT NOT NULL
            CHECK (object_type IN ('template', 'package', 'ui-copy', 'command', 'utility')),
        title TEXT NOT NULL,
        summary TEXT NOT NULL,
        manifest_json TEXT NOT NULL,
        manifest_sha256 TEXT NOT NULL,
        UNIQUE (workspace_id, slug, version)
    )""",
    "CREATE INDEX idx_kit_objects_type_slug ON kit_objects(object_type, slug)",
    """CREATE TABLE managed_projects (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        root_path TEXT NOT NULL UNIQUE,
        stack TEXT NOT NULL DEFAULT 'django',
        base_template_ref TEXT NOT NULL,
        health_status TEXT NOT NULL DEFAULT 'healthy'
            CHECK (health_status IN ('healthy', 'modified_local', 'needs_attention', 'missing')),
        last_verified_at TEXT
    )""",
    """CREATE TABLE installed_objects (
        id INTEGER PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES managed_projects(id) ON DELETE CASCADE,
        object_ref TEXT NOT NULL,
        installed_version TEXT NOT NULL,
        is_ejected INTEGER NOT NULL DEFAULT 0 CHECK (is_ejected IN (0, 1)),
        files_checksum_json TEXT NOT NULL,
        wiring_snapshot_json TEXT NOT NULL DEFAULT '{}',
        installed_at TEXT NOT NULL
    )""",
    "CREATE INDEX idx_installed_project_ref ON installed_objects(project_id, object_ref)",
    """CREATE TABLE audit_events (
        id INTEGER PRIMARY KEY,
        project_id INTEGER REFERENCES managed_projects(id) ON DELETE CASCADE,
        actor TEXT NOT NULL CHECK (actor IN ('ui', 'cli', 'mcp-agent')),
        action TEXT NOT NULL CHECK (action IN (
            'init', 'add', 'remove', 'verify', 'upgrade', 'eject', 'rollback', 'harvest'
        )),
        status TEXT NOT NULL CHECK (status IN ('success', 'blocked', 'failed', 'rolled_back')),
        summary TEXT NOT NULL,
        detail_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )""",
    "CREATE INDEX idx_audit_project_time ON audit_events(project_id, created_at DESC)",
)

MIGRATIONS: tuple[Migration, ...] = ((1, _V1),)


class DatabaseError(Exception):
    """Kesalahan penyimpanan lokal (dasar)."""


class MigrationError(DatabaseError):
    """Migrasi gagal; database dikembalikan ke versi sebelumnya."""


class SchemaTooNewError(DatabaseError):
    """Database dibuat oleh radian-kit yang lebih baru daripada yang terpasang."""


def backup_path(db_path: Path) -> Path:
    return db_path.with_name(db_path.name + ".bak")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _user_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def _validate_migrations(migrations: Sequence[Migration]) -> int:
    versions = [v for v, _ in migrations]
    if versions != list(range(1, len(versions) + 1)):
        raise ValueError(f"Versi migrasi harus berurutan mulai dari 1: {versions}")
    return len(versions)


def _make_backup(db_path: Path) -> Path:
    """Salin konsisten (aman untuk WAL) ``state.db`` -> ``state.db.bak``."""
    target = backup_path(db_path)
    target.unlink(missing_ok=True)
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def restore_backup(db_path: Path) -> None:
    """Pulihkan ``state.db`` dari ``state.db.bak`` (hapus sisa ``-wal``/``-shm``)."""
    bak = backup_path(db_path)
    if not bak.exists():
        raise FileNotFoundError(f"Backup tidak ditemukan: {bak}")
    for suffix in ("-wal", "-shm"):
        db_path.with_name(db_path.name + suffix).unlink(missing_ok=True)
    shutil.copy2(bak, db_path)


class StateDB:
    """Pembungkus koneksi ``state.db`` dengan migrasi otomatis dan operasi CRUD dasar."""

    def __init__(self, path: Path | str | None = None, *, migrations: Sequence[Migration] = MIGRATIONS):
        self.path = Path(path) if path is not None else DEFAULT_DB_PATH
        self._migrations = tuple(migrations)
        self.latest_version = _validate_migrations(self._migrations)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.backup_created: Path | None = None
        self.conn = self._open()
        try:
            self._migrate()
        except BaseException:
            self.conn.close()
            raise

    # -- koneksi & migrasi -------------------------------------------------

    def _open(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, isolation_level=None)  # transaksi dikelola eksplisit
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _migrate(self) -> None:
        current = _user_version(self.conn)
        if current > self.latest_version:
            raise SchemaTooNewError(
                f"state.db versi {current} lebih baru dari versi didukung {self.latest_version}; perbarui radian-kit."
            )
        if current == self.latest_version:
            return
        if current > 0:  # database yang sudah ada -> cadangkan dulu
            self.conn.close()
            self.backup_created = _make_backup(self.path)
            self.conn = self._open()
        for version, statements in self._migrations:
            if version <= current:
                continue
            try:
                self.conn.execute("BEGIN IMMEDIATE")
                for stmt in statements:
                    self.conn.execute(stmt)
                self.conn.execute(f"PRAGMA user_version = {int(version)}")
                self.conn.execute("COMMIT")
            except sqlite3.Error as exc:
                if self.conn.in_transaction:
                    self.conn.execute("ROLLBACK")
                raise MigrationError(f"Migrasi ke versi {version} gagal: {exc}") from exc

    @property
    def schema_version(self) -> int:
        return _user_version(self.conn)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> StateDB:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Transaksi atomik: commit bila sukses, rollback bila ada pengecualian."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    # -- CRUD dasar --------------------------------------------------------

    def add_workspace(
        self,
        namespace: str,
        display_name: str,
        trust_level: str,
        source_type: str,
        source_uri: str,
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO workspaces (namespace, display_name, trust_level, source_type, source_uri)"
            " VALUES (?, ?, ?, ?, ?)",
            (namespace, display_name, trust_level, source_type, source_uri),
        )
        return int(cur.lastrowid or 0)

    def get_workspace(self, namespace: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM workspaces WHERE namespace = ?", (namespace,)).fetchone()

    def list_workspaces(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM workspaces ORDER BY namespace").fetchall()

    def mark_workspace_synced(self, workspace_id: int) -> None:
        self.conn.execute("UPDATE workspaces SET last_synced_at = ? WHERE id = ?", (_now(), workspace_id))

    def update_workspace_source(self, workspace_id: int, source_uri: str) -> None:
        self.conn.execute("UPDATE workspaces SET source_uri = ? WHERE id = ?", (source_uri, workspace_id))

    def delete_workspace(self, workspace_id: int) -> None:
        self.conn.execute("DELETE FROM workspaces WHERE id = ?", (workspace_id,))

    def add_kit_object(
        self,
        workspace_id: int,
        *,
        slug: str,
        version: str,
        object_type: str,
        title: str,
        summary: str,
        manifest: dict[str, Any],
        manifest_sha256: str,
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO kit_objects (workspace_id, slug, version, object_type, title, summary,"
            " manifest_json, manifest_sha256) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                workspace_id,
                slug,
                version,
                object_type,
                title,
                summary,
                json.dumps(manifest, sort_keys=True),
                manifest_sha256,
            ),
        )
        return int(cur.lastrowid or 0)

    def find_kit_objects(self, slug: str | None = None, object_type: str | None = None) -> list[sqlite3.Row]:
        clauses, params = [], []
        if slug is not None:
            clauses.append("slug = ?")
            params.append(slug)
        if object_type is not None:
            clauses.append("object_type = ?")
            params.append(object_type)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.conn.execute(f"SELECT * FROM kit_objects{where} ORDER BY slug, version", params).fetchall()

    def add_managed_project(
        self,
        name: str,
        root_path: str,
        base_template_ref: str,
        *,
        stack: str = "django",
        health_status: str = "healthy",
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO managed_projects (name, root_path, stack, base_template_ref, health_status)"
            " VALUES (?, ?, ?, ?, ?)",
            (name, root_path, stack, base_template_ref, health_status),
        )
        return int(cur.lastrowid or 0)

    def get_managed_project(self, project_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM managed_projects WHERE id = ?", (project_id,)).fetchone()

    def update_project_health(self, project_id: int, health_status: str) -> None:
        self.conn.execute(
            "UPDATE managed_projects SET health_status = ?, last_verified_at = ? WHERE id = ?",
            (health_status, _now(), project_id),
        )

    def forget_project(self, project_id: int) -> None:
        """Hapus proyek dari daftar; objek terpasang & audit ikut terhapus (cascade)."""
        self.conn.execute("DELETE FROM managed_projects WHERE id = ?", (project_id,))

    def add_installed_object(
        self,
        project_id: int,
        object_ref: str,
        installed_version: str,
        *,
        files_checksum: dict[str, str] | None = None,
        wiring_snapshot: dict[str, Any] | None = None,
        is_ejected: bool = False,
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO installed_objects (project_id, object_ref, installed_version, is_ejected,"
            " files_checksum_json, wiring_snapshot_json, installed_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                project_id,
                object_ref,
                installed_version,
                int(is_ejected),
                json.dumps(files_checksum or {}, sort_keys=True),
                json.dumps(wiring_snapshot or {}, sort_keys=True),
                _now(),
            ),
        )
        return int(cur.lastrowid or 0)

    def list_installed_objects(self, project_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM installed_objects WHERE project_id = ? ORDER BY object_ref",
            (project_id,),
        ).fetchall()

    def remove_installed_object(self, project_id: int, object_ref: str) -> None:
        self.conn.execute(
            "DELETE FROM installed_objects WHERE project_id = ? AND object_ref = ?",
            (project_id, object_ref),
        )

    def add_audit_event(
        self,
        *,
        actor: str,
        action: str,
        status: str,
        summary: str,
        project_id: int | None = None,
        detail: dict[str, Any] | None = None,
    ) -> int:
        """Catat audit; menolak detail yang tampak memuat rahasia (docs/06, Retention)."""
        detail_json = json.dumps(detail or {}, sort_keys=True)
        if SECRET_LIKE_RE.search(detail_json) or SECRET_LIKE_RE.search(summary):
            raise ValueError("Audit event tidak boleh memuat nilai rahasia.")
        cur = self.conn.execute(
            "INSERT INTO audit_events (project_id, actor, action, status, summary, detail_json,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (project_id, actor, action, status, summary, detail_json, _now()),
        )
        return int(cur.lastrowid or 0)

    def list_audit_events(self, project_id: int | None = None) -> list[sqlite3.Row]:
        if project_id is None:
            return self.conn.execute("SELECT * FROM audit_events ORDER BY id DESC").fetchall()
        return self.conn.execute(
            "SELECT * FROM audit_events WHERE project_id = ? ORDER BY created_at DESC, id DESC",
            (project_id,),
        ).fetchall()
