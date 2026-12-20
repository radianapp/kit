"""Penjelajah & editor berkas objek katalog (dipakai Visual Board).

Aturan keamanan: semua path dikurung di folder objek (tanpa ``..``, path absolut, atau symlink),
berkas dibatasi ukuran dan harus teks UTF-8, serta penyimpanan ``kit-object.yaml`` divalidasi
skema. Hanya objek milik sendiri (workspace direktori ``trust=local``) yang boleh diubah; objek
lain dapat disalin (fork) ke workspace lokal.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from radian_kit.core import planner as pl
from radian_kit.core import workspaces as ws
from radian_kit.core.db import StateDB
from radian_kit.core.fsutil import replace_file
from radian_kit.core.schemas import SLUG_RE, load_kit_object

MAX_FILE_BYTES = 256 * 1024
MAX_ENTRIES = 500
MAX_DEPTH = 8
_SKIP = ws.SKIP_DIRS


class ObjectFilesError(ws.WorkspaceError):
    """Permintaan berkas objek ditolak (path berbahaya, terlalu besar, bukan teks, dsb.)."""


@dataclass(frozen=True)
class ObjectHandle:
    entry: ws.CatalogEntry
    folder: Path
    editable: bool
    reason: str  # penjelasan bila tidak bisa diedit


def open_object(db: StateDB, ref: str) -> ObjectHandle:
    entry = ws.get_object(db, ref)
    folder = pl.object_source_dir(db, entry)
    row = db.get_workspace(entry.namespace)
    editable = bool(row) and row["source_type"] == "directory" and row["trust_level"] == "local"
    reason = ""
    if not editable:
        reason = (
            "Objek bawaan/komunitas hanya bisa dibaca. "
            "Gunakan 'Salin ke @local' untuk membuat salinan yang bisa diubah."
        )
    return ObjectHandle(entry, folder, editable, reason)


def _confine(folder: Path, rel: str, *, must_exist: bool) -> Path:
    if not rel or "\x00" in rel or rel.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", rel):
        raise ObjectFilesError("Path berkas tidak valid.")
    parts = Path(rel.replace("\\", "/")).parts
    if any(p in ("..", "") for p in parts) or any(p in _SKIP for p in parts[:-1]):
        raise ObjectFilesError("Path berkas tidak valid.")
    target = folder.joinpath(*parts)
    # tolak symlink di sepanjang jalur yang sudah ada
    cur = folder
    for p in parts:
        cur = cur / p
        if cur.is_symlink():
            raise ObjectFilesError("Symlink tidak diizinkan.")
    try:
        target.resolve().relative_to(folder.resolve())
    except ValueError as exc:
        raise ObjectFilesError("Path di luar folder objek.") from exc
    if must_exist and not target.is_file():
        raise ObjectFilesError(f"Berkas tidak ditemukan: {rel}")
    return target


def tree(folder: Path) -> dict[str, Any]:
    """Daftar rata berkas (relatif, '/') + folder; dibatasi jumlah dan kedalaman."""
    files: list[dict[str, Any]] = []
    dirs: list[str] = []
    truncated = False

    def walk(d: Path, depth: int) -> None:
        nonlocal truncated
        if depth > MAX_DEPTH:
            return
        for child in sorted(d.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
            if child.is_symlink() or child.name in _SKIP:
                continue
            if len(files) + len(dirs) >= MAX_ENTRIES:
                truncated = True
                return
            rel = child.relative_to(folder).as_posix()
            if child.is_dir():
                dirs.append(rel)
                walk(child, depth + 1)
            elif child.is_file():
                files.append({"path": rel, "size": child.stat().st_size})

    walk(folder, 0)
    return {"files": files, "dirs": dirs, "truncated": truncated}


def read_file(folder: Path, rel: str) -> dict[str, Any]:
    path = _confine(folder, rel, must_exist=True)
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ObjectFilesError(f"Berkas terlalu besar untuk ditampilkan ({size} byte; batas {MAX_FILE_BYTES}).")
    raw = path.read_bytes()
    if b"\x00" in raw:
        raise ObjectFilesError("Berkas biner tidak dapat ditampilkan.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ObjectFilesError("Berkas bukan teks UTF-8.") from exc
    return {"path": Path(rel).as_posix(), "content": text, "size": size, "language": _language(rel)}


def _language(rel: str) -> str:
    ext = Path(rel).suffix.lower()
    return {
        ".py": "python",
        ".html": "html",
        ".htm": "html",
        ".css": "css",
        ".js": "js",
        ".json": "json",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".md": "md",
        ".toml": "toml",
    }.get(ext, "text")


def write_file(handle: ObjectHandle, rel: str, content: str) -> dict[str, Any]:
    if not handle.editable:
        raise ObjectFilesError(handle.reason)
    if len(content.encode("utf-8")) > MAX_FILE_BYTES:
        raise ObjectFilesError(f"Isi terlalu besar (batas {MAX_FILE_BYTES} byte).")
    if "\x00" in content:
        raise ObjectFilesError("Isi mengandung karakter biner.")
    path = _confine(handle.folder, rel, must_exist=False)
    if rel.replace("\\", "/") == ws.MANIFEST_NAME:
        _validate_manifest(handle, content)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".kit-edit-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        replace_file(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return {"path": Path(rel).as_posix(), "size": path.stat().st_size}


def _validate_manifest(handle: ObjectHandle, content: str) -> None:
    try:
        m = load_kit_object(content)
    except (ValueError, ValidationError) as exc:
        first = str(exc).splitlines()[0:3]
        raise ObjectFilesError("kit-object.yaml tidak valid: " + " ".join(first)) from exc
    if (m.namespace, m.slug) != (handle.entry.namespace, handle.entry.slug):
        raise ObjectFilesError(
            "namespace dan slug di kit-object.yaml tidak boleh diubah di sini; buat objek baru untuk nama berbeda."
        )


def fork(db: StateDB, ref: str, new_slug: str | None = None) -> dict[str, Any]:
    """Salin folder objek ke workspace lokal pertama (direktori, trust=local) dengan namespace/slug baru."""
    src = open_object(db, ref)
    local = next(
        (w for w in db.list_workspaces() if w["trust_level"] == "local" and w["source_type"] == "directory"), None
    )
    if local is None:
        raise ObjectFilesError(
            "Belum ada workspace lokal. Tambahkan folder milik Anda lebih dulu (Katalog > Workspace)."
        )
    slug = new_slug or src.entry.slug
    if not SLUG_RE.match(slug):
        raise ObjectFilesError("Slug harus huruf kecil, angka, dan tanda hubung.")
    root = Path(local["source_uri"])
    target = root / slug
    if target.exists():
        if new_slug:
            raise ObjectFilesError(f"Folder sudah ada, tidak ditimpa: {target}")
        n = 2
        while (root / f"{slug}-{n}").exists():
            n += 1
        slug = f"{slug}-{n}"
        target = root / slug
    shutil.copytree(
        src.folder,
        target,
        ignore=lambda d, names: [n for n in names if n in _SKIP or Path(d, n).is_symlink()],
    )
    manifest = target / ws.MANIFEST_NAME
    data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    data["namespace"], data["slug"] = local["namespace"], slug
    data.setdefault("meta", {})["title"] = f"{data.get('meta', {}).get('title', slug)} (salinan)"
    try:
        from radian_kit.core.schemas import KitObjectManifest

        KitObjectManifest.model_validate(data)
    except ValidationError as exc:
        shutil.rmtree(target, ignore_errors=True)
        raise ObjectFilesError(f"Salinan tidak valid: {exc.errors()[0]['msg']}") from exc
    manifest.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    report = ws.sync_workspace(db, local["namespace"])
    return {
        "ref": f"@{local['namespace']}/{slug}@{data['version']}",
        "folder": str(target),
        "errors": [{"path": p, "message": m} for p, m in report.errors],
    }
