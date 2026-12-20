"""Katalog ``@official`` yang dibundel di paket: lokasi, pendaftaran otomatis, dan pembaruan bersama versi paket.

Urutan lokasi: jejak repo (``<repo>/catalog/official``, saat pengembangan/editable) lalu salinan di dalam paket
(``radian_kit/_catalog/official``, diisi build wheel). Workspace ``@official`` didaftarkan otomatis bila belum ada;
workspace ``official`` yang didaftarkan pengguna sendiri tidak pernah ditimpa, dan pengguna yang menghapus
``@official`` tidak akan melihatnya muncul lagi (``kit workspace restore-official`` mengembalikannya).

Status kecil disimpan di ``bundled.json`` di samping ``state.db`` (tanpa migrasi skema).
"""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from radian_kit import __version__
from radian_kit.core.db import StateDB

NAMESPACE = "official"
STATE_FILE = "bundled.json"
DISABLE_ENV = "RADIAN_KIT_BUNDLED_CATALOG"  # "off" / "0" / "false" mematikan pendaftaran otomatis (mis. di tes)


@dataclass(frozen=True)
class BundledState:
    opted_out: bool = False
    version: str = ""
    source: str = ""


def bundled_catalog_dir() -> Path | None:
    """Folder katalog ``@official`` yang dipakai: repo (dev) bila ada, selain itu salinan di dalam paket."""
    package = Path(__file__).resolve().parents[1]
    repo_root = package.parents[1]
    repo = repo_root / "catalog" / NAMESPACE
    if (repo_root / "pyproject.toml").is_file() and repo.is_dir():
        return repo
    packaged = package / "_catalog" / NAMESPACE
    return packaged if packaged.is_dir() else None


def state_file(db: StateDB) -> Path:
    return db.path.with_name(STATE_FILE)


def read_state(db: StateDB) -> BundledState:
    try:
        raw = json.loads(state_file(db).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return BundledState()
    if not isinstance(raw, dict):
        return BundledState()
    return BundledState(bool(raw.get("opted_out")), str(raw.get("version", "")), str(raw.get("source", "")))


def write_state(db: StateDB, state: BundledState) -> None:
    payload = {"opted_out": state.opted_out, "version": state.version, "source": state.source}
    target = state_file(db)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def disabled_by_env() -> bool:
    return os.environ.get(DISABLE_ENV, "").strip().lower() in {"off", "0", "false", "no"}


def mark_opted_out(db: StateDB) -> None:
    """Dipanggil saat pengguna menghapus ``@official``: jangan didaftarkan ulang otomatis."""
    write_state(db, BundledState(True, read_state(db).version, read_state(db).source))


def ensure_official_workspace(db: StateDB, *, force: bool = False) -> str | None:
    """Daftarkan/perbarui ``@official`` dari salinan bundel. Kembalikan ``added``/``updated`` atau ``None``.

    ``force`` (``restore-official``) mengabaikan pilihan keluar. Tidak pernah melempar galat: kegagalan pendaftaran
    otomatis tidak boleh merusak perintah yang sedang berjalan.
    """
    from radian_kit.core import workspaces as ws

    if disabled_by_env() and not force:
        return None
    src = bundled_catalog_dir()
    if src is None:
        return None
    try:
        state = read_state(db)
        row = db.get_workspace(NAMESPACE)
        uri = str(src)
        if row is None:
            if state.opted_out and not force:
                return None
            ws.add_workspace(db, uri, namespace=NAMESPACE, trust_level="official", display_name="Resmi (official)")
            ws.sync_workspace(db, NAMESPACE)
            write_state(db, BundledState(False, __version__, uri))
            return "added"
        if row["source_uri"] != state.source:
            return None  # didaftarkan pengguna sendiri: tidak pernah ditimpa
        if state.version == __version__ and state.source == uri:
            return None
        if row["source_uri"] != uri:  # paket dipindah/di-upgrade ke lokasi lain
            db.update_workspace_source(row["id"], uri)
        ws.sync_workspace(db, NAMESPACE)
        write_state(db, BundledState(False, __version__, uri))
        return "updated"
    except (OSError, sqlite3.Error, ws.WorkspaceError, ws.CatalogError):
        return None
