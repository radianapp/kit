"""Multi-workspace & indeks katalog objek (``@local``, ``@official``, ``@community``).

Satu workspace = satu namespace yang berisi folder objek, masing-masing dengan ``kit-object.yaml``.
Hasil sinkronisasi diindeks ke tabel ``kit_objects`` di ``state.db``; slug yang sama di workspace
berbeda tidak saling menimpa karena kunci unik indeks = ``(workspace_id, slug, version)``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from radian_kit.core.db import StateDB
from radian_kit.core.schemas import (
    SLUG_RE,
    KitObjectManifest,
    ObjectType,
    load_kit_object,
)

MANIFEST_NAME = "kit-object.yaml"
NAMESPACE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,38}$")
GIT_URL_RE = re.compile(r"^(https?://|ssh://|file://|git@[\w.-]+:)")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}

TRUST_LABELS = {"local": "Milik Saya", "official": "Resmi", "community": "Komunitas"}
LABEL_MANAGED = "Paket Terkelola"
LABEL_COPY_OWNED = "Salin-Milik"

_OBJ_REF_PARSE_RE = re.compile(r"^@(?P<ns>[a-z0-9-]+)/(?P<slug>[a-z0-9-]+)(?:@(?P<ver>[\dA-Za-z.-]+))?$")


class WorkspaceError(Exception):
    """Kesalahan registrasi atau sinkronisasi workspace."""


class CatalogError(Exception):
    """Kesalahan pencarian atau pembacaan objek katalog."""


# =============================================================================
# Registrasi workspace
# =============================================================================


def looks_like_git_url(source: str) -> bool:
    return bool(GIT_URL_RE.match(source)) or source.endswith(".git")


def checkout_dir(db: StateDB, namespace: str) -> Path:
    """Lokasi klon workspace Git: ``<folder state.db>/workspaces/<namespace>``."""
    return db.path.parent / "workspaces" / namespace


def add_workspace(
    db: StateDB,
    source: str,
    *,
    namespace: str | None = None,
    trust_level: str | None = None,
    display_name: str | None = None,
    source_type: str | None = None,
) -> sqlite3.Row:
    """Daftarkan workspace direktori lokal atau repositori Git; kembalikan barisnya."""
    stype = source_type or ("git" if looks_like_git_url(source) else "directory")
    if stype not in ("directory", "git"):
        raise WorkspaceError(f"source_type harus 'directory' atau 'git': {stype}")

    if stype == "directory":
        path = Path(source).expanduser().resolve()
        if not path.is_dir():
            raise WorkspaceError(f"Folder workspace tidak ditemukan: {source}")
        uri = str(path)
        default_ns, default_trust = "local", "local"
    else:
        if source.startswith("-") or not (GIT_URL_RE.match(source) or source.endswith(".git")):
            raise WorkspaceError(f"URL Git tidak valid: {source}")
        uri = source
        default_ns = _namespace_from_url(source)
        default_trust = "community"

    ns = namespace or default_ns
    if not NAMESPACE_RE.match(ns):
        raise WorkspaceError(f"Namespace harus huruf kecil/angka/strip: {ns!r}")
    trust = trust_level or default_trust
    if trust not in TRUST_LABELS:
        raise WorkspaceError(f"trust_level harus salah satu dari {sorted(TRUST_LABELS)}: {trust}")
    if db.get_workspace(ns) is not None:
        raise WorkspaceError(f"Namespace '{ns}' sudah terdaftar.")

    db.add_workspace(ns, display_name or TRUST_LABELS[trust] + f" ({ns})", trust, stype, uri)
    return db.get_workspace(ns)  # type: ignore[return-value]


def _namespace_from_url(url: str) -> str:
    name = re.split(r"[/:]", url.rstrip("/"))[-1]
    name = re.sub(r"\.git$", "", name).lower()
    name = re.sub(r"[^a-z0-9-]+", "-", name).strip("-")
    return name or "community"


def remove_workspace(db: StateDB, namespace: str) -> None:
    """Hapus workspace beserta indeks objeknya (folder di disk tidak disentuh)."""
    row = db.get_workspace(namespace)
    if row is None:
        raise WorkspaceError(f"Workspace '{namespace}' tidak ditemukan.")
    db.delete_workspace(row["id"])
    if namespace == "official":  # jangan didaftarkan ulang otomatis dari salinan bundel
        from radian_kit.core import bundled

        bundled.mark_opted_out(db)


# =============================================================================
# Sinkronisasi indeks
# =============================================================================


@dataclass
class SyncReport:
    namespace: str
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)  # (path relatif, pesan)

    @property
    def indexed(self) -> int:
        return self.added + self.updated + self.unchanged


def _git(args: list[str], cwd: Path | None = None) -> None:
    if shutil.which("git") is None:
        raise WorkspaceError("Perintah 'git' tidak ditemukan di PATH.")
    env = {"GIT_TERMINAL_PROMPT": "0"}
    try:
        subprocess.run(
            ["git", *args],
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
            env={**os.environ, **env},
        )
    except subprocess.CalledProcessError as exc:
        raise WorkspaceError(f"git gagal: {(exc.stderr or exc.stdout or '').strip()}") from exc
    except subprocess.TimeoutExpired as exc:
        raise WorkspaceError("git melebihi batas waktu 300 detik.") from exc


def _materialize(db: StateDB, ws: sqlite3.Row) -> Path:
    """Pastikan sumber workspace tersedia secara lokal dan kembalikan folder akarnya."""
    if ws["source_type"] == "directory":
        root = Path(ws["source_uri"])
        if not root.is_dir():
            raise WorkspaceError(f"Folder workspace hilang: {root}")
        return root
    dest = checkout_dir(db, ws["namespace"])
    if (dest / ".git").is_dir():
        _git(["pull", "--ff-only"], cwd=dest)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        _git(["clone", "--depth", "1", "--", ws["source_uri"], str(dest)])
    return dest


def discover_manifests(root: Path) -> list[Path]:
    """Cari ``kit-object.yaml``; folder objek tidak ditelusuri lebih dalam. Urutan deterministik."""
    found: list[Path] = []

    def walk(directory: Path) -> None:
        manifest = directory / MANIFEST_NAME
        if manifest.is_file():
            found.append(manifest)
            return
        for child in sorted(directory.iterdir(), key=lambda p: p.name):
            if child.is_dir() and not child.is_symlink() and child.name not in SKIP_DIRS:
                walk(child)

    walk(root)
    return found


def sync_workspace(db: StateDB, namespace: str) -> SyncReport:
    """Baca ulang workspace dan perbarui indeks ``kit_objects`` secara atomik."""
    ws = db.get_workspace(namespace)
    if ws is None:
        raise WorkspaceError(f"Workspace '{namespace}' tidak ditemukan.")
    root = _materialize(db, ws)
    report = SyncReport(namespace=namespace)

    valid: dict[tuple[str, str], tuple[KitObjectManifest, str]] = {}
    for path in discover_manifests(root):
        rel = path.relative_to(root).as_posix()
        try:
            raw = path.read_bytes()
            manifest = load_kit_object(raw.decode("utf-8"))
        except (ValueError, ValidationError, UnicodeDecodeError) as exc:
            report.errors.append((rel, _short_error(exc)))
            continue
        # Cegah pemalsuan: manifest hanya boleh mengklaim namespace workspace-nya sendiri.
        if manifest.namespace != namespace:
            report.errors.append(
                (rel, f"namespace manifest '{manifest.namespace}' tidak sama dengan workspace '{namespace}'")
            )
            continue
        key = (manifest.slug, manifest.version)
        if key in valid:
            report.errors.append((rel, f"duplikat {manifest.slug}@{manifest.version} dalam workspace"))
            continue
        valid[key] = (manifest, hashlib.sha256(raw).hexdigest())

    existing = {
        (r["slug"], r["version"]): r
        for r in db.conn.execute("SELECT * FROM kit_objects WHERE workspace_id = ?", (ws["id"],))
    }
    with db.transaction() as conn:
        for key, row in existing.items():
            if key not in valid:
                conn.execute("DELETE FROM kit_objects WHERE id = ?", (row["id"],))
                report.removed += 1
        for key, (manifest, sha) in sorted(valid.items()):
            prev = existing.get(key)
            if prev is not None and prev["manifest_sha256"] == sha:
                report.unchanged += 1
                continue
            data = (
                manifest.meta.title,
                manifest.meta.summary,
                manifest.type,
                json.dumps(manifest.model_dump(mode="json"), sort_keys=True),
                sha,
            )
            if prev is None:
                conn.execute(
                    "INSERT INTO kit_objects (workspace_id, slug, version, title, summary, object_type,"
                    " manifest_json, manifest_sha256) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (ws["id"], manifest.slug, manifest.version, *data),
                )
                report.added += 1
            else:
                conn.execute(
                    "UPDATE kit_objects SET title=?, summary=?, object_type=?, manifest_json=?,"
                    " manifest_sha256=? WHERE id=?",
                    (*data, prev["id"]),
                )
                report.updated += 1
    db.mark_workspace_synced(ws["id"])
    return report


def _short_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        loc = ".".join(str(p) for p in first["loc"])
        return f"{loc}: {first['msg']}" if loc else first["msg"]
    return str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__


# =============================================================================
# Katalog: pencarian & detail
# =============================================================================


@dataclass(frozen=True)
class CatalogEntry:
    namespace: str
    trust_level: str
    slug: str
    version: str
    type: str
    title: str
    summary: str
    category: str
    tags: tuple[str, ...]
    stack: str
    manifest: dict[str, Any]

    @property
    def ref(self) -> str:
        return f"@{self.namespace}/{self.slug}@{self.version}"

    @property
    def trust_label(self) -> str:
        return TRUST_LABELS[self.trust_level]

    @property
    def edit_label(self) -> str:
        return LABEL_MANAGED if self.type == "package" else LABEL_COPY_OWNED


def _semver_key(version: str) -> tuple[Any, ...]:
    core, _, pre = version.partition("-")
    nums = tuple(int(p) for p in core.split("."))
    # Rilis stabil (tanpa pre-release) lebih tinggi daripada pre-release.
    return (*nums, 1 if not pre else 0, pre)


def _latest_key(version: str) -> tuple[Any, ...]:
    """Versi 'terbaru' default: rilis stabil mengalahkan pre-release, lalu SemVer tertinggi."""
    return ("-" not in version, _semver_key(version))


def _entry(row: sqlite3.Row) -> CatalogEntry:
    manifest = json.loads(row["manifest_json"])
    return CatalogEntry(
        namespace=row["namespace"],
        trust_level=row["trust_level"],
        slug=row["slug"],
        version=row["version"],
        type=row["object_type"],
        title=row["title"],
        summary=row["summary"],
        category=manifest["meta"]["category"],
        tags=tuple(manifest["meta"].get("tags", [])),
        stack=manifest["compatibility"]["stack"],
        manifest=manifest,
    )


_SELECT = (
    "SELECT k.*, w.namespace AS namespace, w.trust_level AS trust_level"
    " FROM kit_objects k JOIN workspaces w ON w.id = k.workspace_id"
)


def search_objects(
    db: StateDB,
    query: str = "",
    *,
    workspace: str | None = None,
    object_type: str | None = None,
    stack: str | None = None,
    all_versions: bool = False,
) -> list[CatalogEntry]:
    """Cari objek lintas workspace (tanpa huruf besar/kecil) pada slug, judul, ringkasan, kategori, tag."""
    clauses, params = [], []
    if workspace:
        clauses.append("w.namespace = ?")
        params.append(workspace.lstrip("@"))
    if object_type:
        clauses.append("k.object_type = ?")
        params.append(object_type)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    entries = [_entry(r) for r in db.conn.execute(_SELECT + where, params)]

    needle = query.strip().lower()
    if needle:
        entries = [
            e
            for e in entries
            if all(
                term in " ".join([e.slug, e.title, e.summary, e.category, *e.tags]).lower() for term in needle.split()
            )
        ]
    if stack:
        entries = [e for e in entries if e.stack == stack]
    if not all_versions:
        latest: dict[tuple[str, str], CatalogEntry] = {}
        for e in entries:
            k = (e.namespace, e.slug)
            if k not in latest or _latest_key(e.version) > _latest_key(latest[k].version):
                latest[k] = e
        entries = list(latest.values())
    entries.sort(key=lambda e: _semver_key(e.version), reverse=True)  # versi terbaru dulu
    return sorted(entries, key=lambda e: (e.slug, e.namespace))  # sort stabil


def get_object(db: StateDB, ref: str) -> CatalogEntry:
    """Ambil satu objek dari ``@ns/slug[@versi]`` atau ``slug`` saja (harus tidak ambigu)."""
    ref = ref.strip()
    m = _OBJ_REF_PARSE_RE.match(ref)
    if m:
        ns, slug, ver = m["ns"], m["slug"], m["ver"]
    elif SLUG_RE.match(ref):
        ns, slug, ver = None, ref, None
    else:
        raise CatalogError(f"Format ref tidak valid: {ref!r} (gunakan @namespace/slug[@versi] atau slug)")

    clauses, params = ["k.slug = ?"], [slug]
    if ns:
        clauses.append("w.namespace = ?")
        params.append(ns)
    if ver:
        clauses.append("k.version = ?")
        params.append(ver)
    entries = [_entry(r) for r in db.conn.execute(_SELECT + " WHERE " + " AND ".join(clauses), params)]
    if not entries:
        raise CatalogError(f"Objek tidak ditemukan: {ref}")

    by_ns: dict[str, CatalogEntry] = {}
    for e in entries:
        if e.namespace not in by_ns or _latest_key(e.version) > _latest_key(by_ns[e.namespace].version):
            by_ns[e.namespace] = e
    if len(by_ns) > 1:
        options = ", ".join(f"@{n}/{slug}" for n in sorted(by_ns))
        raise CatalogError(f"Slug '{slug}' ada di beberapa workspace; pilih salah satu: {options}")
    return next(iter(by_ns.values()))


# =============================================================================
# Kerangka objek baru
# =============================================================================

_CATEGORY_BY_TYPE: dict[str, str] = {
    "template": "Template Utama",
    "package": "Fitur Inti Backend",
    "ui-copy": "Komponen UI Interaktif",
    "command": "Perintah Kerja & DevOps",
    "utility": "Perintah Kerja & DevOps",
}


def new_object(
    db: StateDB,
    slug: str,
    *,
    object_type: ObjectType = "package",
    workspace: str = "local",
    title: str | None = None,
    author: str = "Pengembang Lokal",
) -> Path:
    """Buat folder kerangka objek di workspace direktori; kembalikan path ``kit-object.yaml``."""
    if not SLUG_RE.match(slug):
        raise WorkspaceError(f"Slug harus lowercase-kebab-case (3-50 karakter): {slug!r}")
    ws = db.get_workspace(workspace.lstrip("@"))
    if ws is None:
        raise WorkspaceError(f"Workspace '{workspace}' belum terdaftar; jalankan 'workspace add <folder>' dulu.")
    if ws["source_type"] != "directory":
        raise WorkspaceError(f"Workspace '{workspace}' bertipe git (hanya-baca); pilih workspace direktori.")
    target = Path(ws["source_uri"]) / slug
    if target.exists():
        raise WorkspaceError(f"Folder sudah ada, tidak ditimpa: {target}")

    install: dict[str, Any]
    files: dict[str, str] = {}
    if object_type == "template":
        install = {"copier_source": "./template"}
        files = {
            "template/copier.yml": "project_name:\n  type: str\n  help: Nama proyek\n",
            "template/config/kit_apps.py": "KIT_INSTALLED_APPS: list[str] = []\n",
            "template/config/kit_urls.py": "KIT_URLPATTERNS: list = []\n",
            "template/config/kit_middleware.py": "KIT_MIDDLEWARE: list[str] = []\n",
        }
    elif object_type == "ui-copy":
        dest = f"templates/{slug}/example.html"
        install = {"copy_files": [{"src": "files/example.html", "dest": dest}]}
        files = {"files/example.html": "<!-- Ganti dengan komponen Anda -->\n"}
    else:
        install = {"packages": []}
        files = {"files/.gitkeep": ""}

    data = {
        "schema_version": "1.1",
        "namespace": ws["namespace"],
        "slug": slug,
        "version": "0.1.0",
        "type": object_type,
        "meta": {
            "title": title or slug.replace("-", " ").title(),
            "summary": "Objek baru dari kerangka radian-kit; ganti ringkasan ini dengan bahasa awam.",
            "category": _CATEGORY_BY_TYPE[object_type],
            "author": author,
            "license": "MIT",
            "tags": [],
        },
        "compatibility": {"stack": "django"},
        "requires": [],
        "conflicts": [],
        "parameters": [],
        "install": {**install, "hooks_policy": "forbidden"},
        "usage": {
            "quick_start": "Jelaskan langkah pakai setelah terpasang.",
            "ai_hint": "Satu kalimat arahan untuk AI coding agent.",
        },
    }
    KitObjectManifest.model_validate(data)  # kerangka harus selalu valid

    target.mkdir(parents=True)
    manifest_path = target / MANIFEST_NAME
    manifest_path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    for rel, content in files.items():
        f = target / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")
    return manifest_path
