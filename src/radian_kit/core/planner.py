"""Dry-run planner: ringkasan bahasa manusia + diff baris kode + ``plan_id`` deterministik.

Planner tidak pernah menulis ke proyek target. Untuk ``init``, Template Utama dirender ke folder
sementara dan seluruh analisis (benturan file, simulasi wiring) dilakukan terhadap hasil render itu.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import ValidationError

from radian_kit.adapters.base import AdapterError, FileChange, FileDiffPlan, StackAdapter
from radian_kit.core.db import StateDB
from radian_kit.core.resolver import (
    Conflict,
    InstalledObject,
    ProjectContext,
    Resolution,
    _check_entries,
    entry_id,
    parse_requirement,
    parse_version,
    resolve_additions,
    resolve_removals,
)
from radian_kit.core.schemas import (
    MANAGED_REGISTRY_FILES,
    LockedFileEntry,
    LockedObjectEntry,
    ProjectLockfile,
    ProjectRecipe,
    _validate_safe_rel_path,
    load_kit_object,
    load_lockfile,
    load_recipe,
)
from radian_kit.core.workspaces import (
    CatalogEntry,
    CatalogError,
    checkout_dir,
    discover_manifests,
    get_object,
    search_objects,
)

RECIPE_FILE = "kit.yaml"
LOCK_FILE = "kit.lock.toml"
RESERVED_DESTS = {RECIPE_FILE, LOCK_FILE}
UI_PARAM_RE = re.compile(r"\[\[\s*([a-z][a-z0-9_]*)\s*\]\]")
DEST_PARAM_RE = re.compile(r"(?:\[\[|\{\{)\s*([a-z][a-z0-9_]*)\s*(?:\]\]|\}\})")


class PlanError(Exception):
    """Rencana tidak dapat disusun (proyek tak valid, objek rusak, parameter salah)."""


# =============================================================================
# Keadaan proyek
# =============================================================================


@dataclass
class ProjectState:
    root: Path
    recipe: ProjectRecipe | None
    lock: ProjectLockfile | None

    @property
    def managed(self) -> bool:
        return self.recipe is not None and self.lock is not None

    def context(self) -> ProjectContext:
        stack = self.recipe.project.stack if self.recipe else "django"
        runtime = {"python": ".".join(map(str, sys.version_info[:3]))}
        if self.recipe:
            runtime[stack] = self.recipe.project.runtime_version
        installed = tuple(
            InstalledObject(o.namespace, o.slug, o.version, o.wiring_snapshot)
            for o in (self.lock.objects if self.lock else [])
        )
        return ProjectContext(stack=stack, runtime=runtime, installed=installed)


def load_project_state(root: Path) -> ProjectState:
    root = Path(root)
    try:
        recipe = load_recipe(root / RECIPE_FILE) if (root / RECIPE_FILE).is_file() else None
        lock = load_lockfile(root / LOCK_FILE) if (root / LOCK_FILE).is_file() else None
    except (ValueError, ValidationError, tomllib.TOMLDecodeError, yaml.YAMLError) as exc:
        raise PlanError(f"kit.yaml / kit.lock.toml tidak valid: {str(exc).splitlines()[0]}") from exc
    return ProjectState(root, recipe, lock)


# =============================================================================
# Model rencana
# =============================================================================


@dataclass(frozen=True)
class FilePlan:
    object_id: str
    dest: str
    action: Literal["create", "unchanged", "update", "delete", "keep"]
    sha256: str | None = None
    reason: str = ""


@dataclass(frozen=True)
class PlannedObject:
    ref: str
    object_id: str
    namespace: str
    slug: str
    version: str
    type: str
    title: str
    trust_level: str
    manifest_sha256: str
    params: dict[str, Any]
    files: tuple[FilePlan, ...]
    wiring: dict[str, Any]  # snapshot wiring tervalidasi adapter
    packages: tuple[str, ...]
    dev_packages: tuple[str, ...]
    env_keys: tuple[str, ...]
    has_migrations: bool
    auto_added: bool = False


@dataclass(frozen=True)
class PlannedRemoval:
    object_id: str
    version: str
    files: tuple[FilePlan, ...]
    has_wiring: bool
    packages: tuple[str, ...]
    dev_packages: tuple[str, ...] = ()
    had_migrations: bool = False


@dataclass(frozen=True)
class PlannedTemplate:
    ref: str
    version: str
    manifest_sha256: str
    title: str
    namespace: str
    trust_level: str
    source: Path  # folder sumber Copier
    answers: dict[str, Any]
    files: tuple[str, ...]
    kept: tuple[str, ...] = ()  # berkas pengguna yang sudah ada di path template: dipertahankan, template dilewati
    merged: tuple[str, ...] = ()  # berkas pengguna yang digabung baris per baris (mis. .gitignore)


@dataclass
class Plan:
    kind: Literal["init", "change"]
    project_root: str
    stack: str
    adds: list[PlannedObject] = field(default_factory=list)
    removals: list[PlannedRemoval] = field(default_factory=list)
    template: PlannedTemplate | None = None
    project_name: str = ""
    packages_add: list[str] = field(default_factory=list)
    packages_dev_add: list[str] = field(default_factory=list)
    packages_remove: list[str] = field(default_factory=list)
    packages_dev_remove: list[str] = field(default_factory=list)
    wiring_changes: FileDiffPlan = field(default_factory=FileDiffPlan)
    missing_deps: list[str] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    blocked_hooks: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    needs_migration: bool = False
    env_keys: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    human_summary: str = ""
    base_fingerprint: str = ""
    is_upgrade: bool = False
    plan_id: str = ""
    previous: dict[str, bytes] = field(default_factory=dict, repr=False, compare=False)
    rendered: dict[str, bytes] = field(default_factory=dict, repr=False, compare=False)

    @property
    def ok(self) -> bool:
        return not (self.missing_deps or self.conflicts or self.blocked_hooks)

    @property
    def files_to_add(self) -> list[str]:
        files = [f.dest for o in self.adds for f in o.files if f.action == "create"]
        tpl = self.template
        tpl_files = [f for f in tpl.files if f not in tpl.kept and f not in tpl.merged] if tpl else []
        return [*tpl_files, *files]

    @property
    def files_to_remove(self) -> list[str]:
        gone = [f.dest for r in self.removals for f in r.files if f.action == "delete"]
        return gone + [f.dest for o in self.adds for f in o.files if f.action == "delete"]

    @property
    def diff(self) -> str:
        """Diff baris kode: file Copy-Own baru + perubahan registry wiring."""
        parts = []
        for dest in sorted(self.rendered):
            text = self.rendered[dest].decode("utf-8", "replace")
            before = self.previous.get(dest)
            parts.append(FileChange(dest, before.decode("utf-8", "replace") if before is not None else None, text).diff)
        parts.append(self.wiring_changes.diff)
        return "".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "status": "ok" if self.ok else "blocked",
            "kind": self.kind,
            "human_summary": self.human_summary,
            "missing_deps": self.missing_deps,
            "conflicts": [{"kind": c.kind, "message": c.message, "refs": list(c.refs)} for c in self.conflicts],
            "blocked_hooks": self.blocked_hooks,
            "files_to_add": self.files_to_add,
            "files_kept": list(self.template.kept) if self.template else [],
            "files_merged": list(self.template.merged) if self.template else [],
            "files_to_remove": self.files_to_remove,
            "wiring_changes": [c.path for c in self.wiring_changes.changes],
            "packages_add": self.packages_add + self.packages_dev_add,
            "packages_remove": self.packages_remove + self.packages_dev_remove,
            "needs_migration": self.needs_migration,
            "env_keys": self.env_keys,
            "next_steps": self.next_steps,
            "warnings": self.warnings,
        }


def compute_plan_id(plan: Plan) -> str:
    """Sidik jari deterministik atas isi rencana (bukan waktu)."""
    payload = {
        "kind": plan.kind,
        "root": Path(plan.project_root).as_posix(),
        "stack": plan.stack,
        "template": plan.template
        and {
            "ref": plan.template.ref,
            "sha": plan.template.manifest_sha256,
            "answers": plan.template.answers,
            "kept": plan.template.kept,
            "merged": plan.template.merged,
        },
        "adds": [
            {
                "ref": o.ref,
                "sha": o.manifest_sha256,
                "params": o.params,
                "files": [(f.dest, f.action, f.sha256) for f in o.files],
                "wiring": o.wiring,
                "pkgs": [o.packages, o.dev_packages],
            }
            for o in plan.adds
        ],
        "removals": [
            {
                "id": r.object_id,
                "v": r.version,
                "files": [(f.dest, f.action, f.sha256) for f in r.files],
                "w": r.has_wiring,
            }
            for r in plan.removals
        ],
        "wiring": [(c.path, c.after) for c in plan.wiring_changes.changes],
        "pkgs": [plan.packages_add, plan.packages_dev_add, plan.packages_remove, plan.packages_dev_remove],
        "base": plan.base_fingerprint,
    }
    if plan.is_upgrade:
        payload["upgrade"] = True
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    return f"plan-{digest[:16]}"


def base_fingerprint(root: Path, dests: Sequence[str]) -> str:
    """Keadaan proyek yang menjadi dasar rencana; berubah bila kit.yaml/lock/file tujuan berubah."""
    h = hashlib.sha256()
    for rel in (RECIPE_FILE, LOCK_FILE, *sorted(set(dests))):
        p = root / rel
        h.update(rel.encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest() if p.is_file() else b"-")
    return h.hexdigest()


# Berkas dokumen yang boleh sudah ada saat ``init`` (hasil Tahap 1 Blueprint); berkas template di path yang
# sama dilewati. Berkas lain yang bertabrakan (kode/konfigurasi) berarti adopsi proyek lama: ditolak.
_DOC_PREFIXES = ("readme", "license", "licence", "changelog", "notice", "authors", "contributing", "decisions")
_DOC_SUFFIXES = (".md", ".markdown", ".rst", ".txt", ".adoc")
MERGE_FILES = frozenset({".gitignore"})
SKIP_DIRS = frozenset({".git"})


def is_doc_file(rel: str) -> bool:
    parts = rel.split("/")
    name = parts[-1].lower()
    return parts[0].lower() in ("docs", "doc") or name.endswith(_DOC_SUFFIXES) or name.startswith(_DOC_PREFIXES)


def existing_entries(root: Path) -> tuple[list[str], list[str]]:
    """(berkas, folder) yang sudah ada di ``root`` (relatif, posix), tanpa ``.git``. Symlink dicatat sebagai berkas."""
    files: list[str] = []
    dirs: list[str] = []
    if not root.is_dir():
        return files, dirs
    for dirpath, dirnames, filenames in os.walk(root):  # tidak mengikuti symlink folder
        links = [d for d in dirnames if Path(dirpath, d).is_symlink()]
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and d not in links)
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        if rel_dir != ".":
            dirs.append(rel_dir)
        for name in [*filenames, *links]:
            files.append(name if rel_dir == "." else f"{rel_dir}/{name}")
    return sorted(files), dirs


def init_fingerprint(root: Path) -> str:
    """Sidik jari isi folder sebelum ``init``; ``"init"`` bila folder belum ada atau kosong."""
    files, _ = existing_entries(root)
    if not files:
        return "init"
    h = hashlib.sha256()
    for rel in files:
        p = root / rel
        h.update(rel.encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest() if p.is_file() and not p.is_symlink() else b"-")
    return h.hexdigest()


# =============================================================================
# Parameter & render
# =============================================================================

_TRUE = {"true", "yes", "1", "ya", "on"}
_FALSE = {"false", "no", "0", "tidak", "off"}


def resolve_params(manifest: Mapping[str, Any], supplied: Mapping[str, Any]) -> dict[str, Any]:
    """Gabungkan parameter pengguna + default manifest dan validasi tipe/pilihan/wajib."""
    out: dict[str, Any] = {}
    for p in manifest.get("parameters", []):
        name, ptype = p["name"], p["type"]
        if name in supplied:
            raw = supplied[name]
        elif p["default"] is not None:
            raw = p["default"]
        elif p["required"]:
            raise PlanError(f"Parameter wajib '{name}' ({p['label']}) belum diisi.")
        else:
            continue
        if ptype == "bool":
            if isinstance(raw, bool):
                value: Any = raw
            elif str(raw).strip().lower() in _TRUE:
                value = True
            elif str(raw).strip().lower() in _FALSE:
                value = False
            else:
                raise PlanError(f"Parameter '{name}' harus true/false, bukan {raw!r}.")
        elif ptype == "int":
            try:
                value = int(raw)
            except (TypeError, ValueError):
                raise PlanError(f"Parameter '{name}' harus bilangan bulat, bukan {raw!r}.") from None
        elif ptype == "choice":
            value = str(raw)
            if value not in p["choices"]:
                raise PlanError(f"Parameter '{name}' harus salah satu dari {p['choices']}, bukan {value!r}.")
        else:
            value = str(raw)
        out[name] = value
    return out


def _text(value: Any) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


def _substitute(text: str, params: Mapping[str, Any], pattern: re.Pattern[str], where: str) -> str:
    def repl(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in params:
            raise PlanError(f"Placeholder '{key}' di {where} tidak punya parameter.")
        return _text(params[key])

    return pattern.sub(repl, text)


_PUBSPEC_NAME_RE = re.compile(r"^name:\s*([a-z_][a-z0-9_]*)\s*$", re.MULTILINE)


def _dart_package_name(root: Path) -> str | None:
    pubspec = root / "pubspec.yaml"
    if not pubspec.is_file():
        return None
    m = _PUBSPEC_NAME_RE.search(pubspec.read_text(encoding="utf-8", errors="replace"))
    return m.group(1) if m else None


def _substitute_deep(value: Any, params: Mapping[str, Any], where: str) -> Any:
    """Terapkan ``[[ param ]]`` ke semua string di dalam struktur (mis. wiring: import URI memuat nama paket)."""
    if isinstance(value, str):
        return _substitute(value, params, UI_PARAM_RE, where)
    if isinstance(value, list):
        return [_substitute_deep(v, params, where) for v in value]
    if isinstance(value, dict):
        return {k: _substitute_deep(v, params, where) for k, v in value.items()}
    return value


def _safe_dest(dest: str, root: Path) -> str:
    try:
        cleaned = _validate_safe_rel_path(dest)
    except ValueError as exc:
        raise PlanError(str(exc)) from exc
    cleaned = _norm_posix(cleaned)
    if ":" in cleaned:
        # Di Windows ':' berarti drive ('apps/C:/x') atau alternate data stream ('a.txt:x');
        # di OS lain lolos sebagai nama folder biasa. Tolak di semua platform agar perilaku sama.
        raise PlanError(f"Tujuan salin '{cleaned}' tidak boleh berisi ':' (drive/stream Windows).")
    managed = set(MANAGED_REGISTRY_FILES)
    first = cleaned.split("/")[0].lower()
    if cleaned in RESERVED_DESTS or cleaned in managed:
        raise PlanError(f"Tujuan salin '{cleaned}' dikelola radian-kit dan tidak boleh ditulis objek.")
    if first == ".git" or cleaned.split("/")[-1].lower().startswith(".env"):
        raise PlanError(f"Tujuan salin '{cleaned}' dilarang (berkas git/rahasia).")
    if not (root / cleaned).resolve().is_relative_to(root.resolve()):
        raise PlanError(f"Tujuan salin '{cleaned}' keluar dari root proyek.")
    return cleaned


def _norm_posix(path: str) -> str:
    """Buang segmen '.' dan '//' berulang."""
    parts = [p for p in path.split("/") if p not in ("", ".")]
    return "/".join(parts)


# =============================================================================
# Lokasi sumber objek
# =============================================================================


def object_source_dir(db: StateDB, entry: CatalogEntry) -> Path:
    """Folder objek di workspace (tempat ``kit-object.yaml`` berada)."""
    ws = db.get_workspace(entry.namespace)
    if ws is None:
        raise PlanError(f"Workspace '{entry.namespace}' tidak ditemukan.")
    root = Path(ws["source_uri"]) if ws["source_type"] == "directory" else checkout_dir(db, entry.namespace)
    if root.is_dir():
        for manifest in discover_manifests(root):
            try:
                m = load_kit_object(manifest)
            except (ValueError, ValidationError):
                continue
            if (m.namespace, m.slug, m.version) == (entry.namespace, entry.slug, entry.version):
                return manifest.parent
    raise PlanError(f"Folder sumber {entry.ref} tidak ditemukan; jalankan 'workspace sync'.")


def _manifest_sha(db: StateDB, entry: CatalogEntry) -> str:
    row = db.conn.execute(
        "SELECT k.manifest_sha256 FROM kit_objects k JOIN workspaces w ON w.id = k.workspace_id"
        " WHERE w.namespace = ? AND k.slug = ? AND k.version = ?",
        (entry.namespace, entry.slug, entry.version),
    ).fetchone()
    return str(row[0]) if row else ""


def _inside(base: Path, rel: str, what: str) -> Path:
    path = (base / rel).resolve()
    if not path.is_relative_to(base.resolve()):
        raise PlanError(f"{what} '{rel}' keluar dari folder objek.")
    return path


# =============================================================================
# Penyusunan rencana
# =============================================================================


def plan_change(
    db: StateDB,
    project_root: Path | str,
    adapter: StackAdapter,
    *,
    add: Sequence[str] = (),
    remove: Sequence[str] = (),
    params: Mapping[str, Any] | None = None,
    approved_hooks: Sequence[str] = (),
) -> Plan:
    """Rencana ``add``/``remove`` pada proyek yang sudah dikelola radian-kit."""
    root = Path(project_root).resolve()
    state = load_project_state(root)
    if not state.managed:
        raise PlanError(f"{root} bukan proyek radian-kit (kit.yaml / kit.lock.toml tidak lengkap); jalankan 'init'.")
    if not add and not remove:
        raise PlanError("Tidak ada objek untuk ditambah atau dicabut.")
    assert state.recipe is not None
    return _build(
        db,
        kind="change",
        project_root=root,
        analysis_root=root,
        adapter=adapter,
        state=state,
        add=add,
        remove=remove,
        params=params or {},
        approved_hooks=approved_hooks,
        project_name=state.recipe.project.name,
    )


def plan_init(
    db: StateDB,
    project_root: Path | str,
    adapter: StackAdapter,
    *,
    template: str,
    name: str,
    answers: Mapping[str, Any] | None = None,
    add: Sequence[str] = (),
    params: Mapping[str, Any] | None = None,
    approved_hooks: Sequence[str] = (),
    runtime_version: str | None = None,
) -> Plan:
    """Rencana ``init``: Template Utama (Copier) + objek awal.

    Folder boleh belum ada, kosong, atau berisi dokumen (mis. hasil Blueprint): dokumen di path yang sama dengan
    berkas template dipertahankan, ``.gitignore`` digabung. Bentrok dengan berkas kode/konfigurasi ditolak.
    """
    root = Path(project_root).resolve()
    if root.exists() and not root.is_dir():
        raise PlanError(f"{root} bukan folder.")
    if (root / RECIPE_FILE).exists():
        raise PlanError(
            f"{root} sudah proyek radian-kit ({RECIPE_FILE} ada); gunakan 'kit add' untuk menambah komponen."
        )
    existing, _ = existing_entries(root)
    try:
        tpl = get_object(db, template)
    except CatalogError as exc:
        raise PlanError(str(exc)) from exc
    if tpl.type != "template":
        raise PlanError(f"{tpl.ref} bukan Template Utama (tipe '{tpl.type}').")
    if tpl.stack != adapter.name:
        raise PlanError(f"Template untuk stack '{tpl.stack}', adapter aktif '{adapter.name}'.")
    source_dir = object_source_dir(db, tpl)
    csrc = tpl.manifest["install"].get("copier_source") or ""
    if re.match(r"^[a-z][a-z0-9+.-]*:", csrc) or Path(csrc).is_absolute():
        raise PlanError(f"copier_source '{csrc}' harus path relatif di dalam folder objek.")
    src = _inside(source_dir, csrc, "copier_source")
    if not src.is_dir():
        raise PlanError(f"Folder template Copier tidak ditemukan: {csrc}")

    answers = _answers_with_name(src, name, answers)
    tmp = Path(tempfile.mkdtemp(prefix="radian-kit-plan-"))
    try:
        run_copier(src, tmp, dict(answers or {}))
        files = tuple(sorted(p.relative_to(tmp).as_posix() for p in tmp.rglob("*") if p.is_file()))
        clash = sorted(set(files) & set(existing))
        merged = tuple(f for f in clash if f in MERGE_FILES)
        kept = tuple(f for f in clash if f not in MERGE_FILES and is_doc_file(f))
        blocked = [f for f in clash if f not in merged and f not in kept]
        if blocked:
            shown = ", ".join(blocked[:8]) + (f", dan {len(blocked) - 8} lainnya" if len(blocked) > 8 else "")
            raise PlanError(
                f"Folder sudah berisi berkas yang juga dibuat template: {shown}. Ini tampak seperti proyek yang "
                "sudah ada (adopsi belum didukung). Pindahkan berkas itu atau pilih folder baru."
            )
        planned_tpl = PlannedTemplate(
            tpl.ref,
            tpl.version,
            _manifest_sha(db, tpl),
            tpl.title,
            tpl.namespace,
            tpl.trust_level,
            src,
            dict(answers or {}),
            files,
            kept,
            merged,
        )
        runtime = runtime_version or getattr(adapter, "default_runtime", "6.1")
        try:
            recipe = ProjectRecipe.model_validate(
                {
                    "project": {"name": name, "slug": slugify(name), "stack": adapter.name, "runtime_version": runtime},
                    "template": {"ref": f"@{tpl.namespace}/{tpl.slug}@{tpl.version}", "answers": dict(answers or {})},
                }
            )
        except ValidationError as exc:
            raise PlanError(f"Nama proyek tidak valid: {exc.errors()[0]['msg']}") from exc
        state = ProjectState(root, recipe, None)
        return _build(
            db,
            kind="init",
            project_root=root,
            analysis_root=tmp,
            adapter=adapter,
            state=state,
            add=add,
            remove=(),
            params=params or {},
            approved_hooks=approved_hooks,
            project_name=name,
            template=planned_tpl,
            existing=existing,
            init_base=init_fingerprint(root),
            param_defaults={p: name for p in NAME_PARAMS},
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


#: Pertanyaan Copier yang diisi dari ``--name`` bila pengguna tidak menjawabnya sendiri.
NAME_ANSWER = "project_name"
#: Parameter objek yang bawaannya mengikuti nama proyek saat ``init`` (bila tidak diberikan pengguna).
NAME_PARAMS: tuple[str, ...] = ("brand_name",)


def _answers_with_name(src: Path, name: str, answers: Mapping[str, Any] | None) -> dict[str, Any]:
    """Isi jawaban ``project_name`` dari nama proyek bila template menanyakannya dan belum dijawab."""
    out = dict(answers or {})
    if NAME_ANSWER in out or not name:
        return out
    for fname in ("copier.yml", "copier.yaml"):
        cfg = src / fname
        if cfg.is_file():
            try:
                questions = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
            except yaml.YAMLError:
                return out  # biarkan Copier yang melaporkan berkas rusak
            if isinstance(questions, dict) and NAME_ANSWER in questions:
                out[NAME_ANSWER] = name
            break
    return out


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "project"


def run_copier(src: Path, dst: Path, answers: dict[str, Any]) -> None:
    """Jalankan Copier tanpa ``unsafe`` (``_tasks`` pada template otomatis ditolak)."""
    import copier

    try:
        copier.run_copy(str(src), str(dst), data=answers, defaults=True, overwrite=True, unsafe=False, quiet=True)
    except Exception as exc:  # copier melempar beragam tipe (UnsafeTemplateError, pertanyaan tanpa default, dll.)
        raise PlanError(f"Copier gagal: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}") from exc


def _build(
    db: StateDB,
    *,
    kind: Literal["init", "change"],
    project_root: Path,
    analysis_root: Path,
    adapter: StackAdapter,
    state: ProjectState,
    add: Sequence[str],
    remove: Sequence[str],
    params: Mapping[str, Any],
    approved_hooks: Sequence[str],
    project_name: str,
    template: PlannedTemplate | None = None,
    existing: Sequence[str] = (),
    init_base: str = "init",
    param_defaults: Mapping[str, Any] | None = None,
) -> Plan:
    ctx = state.context()
    res_add = resolve_additions(db, add, ctx, approved_hooks=approved_hooks) if add else Resolution()
    res_rm = resolve_removals(db, remove, ctx) if remove else Resolution()
    plan = Plan(kind, str(project_root), adapter.name, template=template, project_name=project_name)
    plan.missing_deps = [*res_add.missing, *res_rm.missing]
    plan.conflicts = [*res_add.conflicts, *res_rm.conflicts]
    plan.blocked_hooks = list(res_add.blocked_hooks)
    plan.warnings = [*res_add.warnings, *res_rm.warnings]
    both = set(res_add.requested) & set(res_rm.requested)
    for oid in sorted(both):
        plan.conflicts.append(Conflict("add_and_remove", f"{oid} diminta ditambah sekaligus dicabut.", (oid,)))

    auto_ids = {entry_id(e) for e in res_add.auto_added}
    if plan.ok:
        defaults = dict(param_defaults or {})
        package = _dart_package_name(analysis_root)
        if package:  # proyek Flutter: parameter `package_name` (import package:...) mengikuti pubspec.yaml
            defaults.setdefault("package_name", package)
        _plan_additions(db, plan, analysis_root, adapter, res_add, params, auto_ids, defaults)
    if plan.ok:
        _plan_removals(db, plan, analysis_root, state, res_rm, res_add)
    if plan.ok and existing:  # init di folder berisi dokumen: salinan komponen tidak boleh menimpa berkas pengguna
        taken = sorted({f.dest for o in plan.adds for f in o.files if f.action == "create"} & set(existing))
        for dest in taken:
            plan.conflicts.append(Conflict("file_exists", f"'{dest}' sudah ada di folder; tidak ditimpa.", (dest,)))
    if plan.ok:
        _plan_wiring(plan, analysis_root, adapter, state)
    if plan.ok:
        plan.base_fingerprint = (
            base_fingerprint(project_root, [f.dest for o in plan.adds for f in o.files])
            if kind == "change"
            else init_base
        )
    _finalize(plan)
    return plan


def _plan_additions(
    db: StateDB,
    plan: Plan,
    analysis_root: Path,
    adapter: StackAdapter,
    res: Resolution,
    params: Mapping[str, Any],
    auto_ids: set[str],
    param_defaults: Mapping[str, Any],
) -> None:
    claimed: dict[str, str] = {}
    consumed: set[str] = set()
    for entry in res.order:
        oid = entry_id(entry)
        try:
            obj = _render_object(
                db, plan, analysis_root, adapter, entry, params, claimed, consumed, oid in auto_ids, param_defaults
            )
        except PlanError as exc:
            plan.conflicts.append(Conflict("invalid_object", f"{entry.ref}: {exc}", (oid,)))
            continue
        plan.adds.append(obj)
    unknown = set(params) - consumed
    if unknown:
        plan.warnings.append(f"Parameter tidak dikenali oleh objek mana pun: {', '.join(sorted(unknown))}.")


def _render_object(
    db: StateDB,
    plan: Plan,
    analysis_root: Path,
    adapter: StackAdapter,
    entry: CatalogEntry,
    params: Mapping[str, Any],
    claimed: dict[str, str],
    consumed: set[str],
    auto: bool,
    param_defaults: Mapping[str, Any] | None = None,
    locked: LockedObjectEntry | None = None,
) -> PlannedObject:
    manifest = entry.manifest
    install = manifest["install"]
    oid = entry_id(entry)
    declared = {p["name"] for p in manifest.get("parameters", [])}
    consumed |= declared & set(params)
    given = {k: v for k, v in (param_defaults or {}).items() if k in declared}  # mis. brand_name = nama proyek
    given.update({k: v for k, v in params.items() if k in declared})
    resolved = resolve_params(manifest, given)
    source_dir = object_source_dir(db, entry) if install.get("copy_files") else None
    files: list[FilePlan] = []
    locked_files = {f.path: f for f in locked.files} if locked else {}
    for rule in install.get("copy_files", []):
        assert source_dir is not None
        src = _inside(source_dir, rule["src"], "src")
        if not src.is_file():
            raise PlanError(f"File sumber '{rule['src']}' tidak ada.")
        dest = _safe_dest(_substitute(rule["dest"], resolved, DEST_PARAM_RE, f"dest '{rule['dest']}'"), analysis_root)
        raw = src.read_bytes()
        try:
            content = _substitute(raw.decode("utf-8"), resolved, UI_PARAM_RE, rule["src"]).encode("utf-8")
        except UnicodeDecodeError:
            content = raw  # berkas biner disalin apa adanya
        sha = hashlib.sha256(content).hexdigest()
        if dest in claimed:
            raise PlanError(f"Tujuan '{dest}' juga ditulis oleh {claimed[dest]}.")
        claimed[dest] = oid
        target = analysis_root / dest
        old = locked_files.get(dest)
        if old is not None:
            files.append(_upgrade_file(plan, oid, dest, content, sha, target, old, bool(locked and locked.is_ejected)))
        elif target.is_file():
            if target.read_bytes() != content:
                raise PlanError(f"File '{dest}' sudah ada dengan isi berbeda; tidak ditimpa.")
            files.append(FilePlan(oid, dest, "unchanged", sha, "sudah ada, isi sama"))
        elif target.exists():
            raise PlanError(f"Tujuan '{dest}' sudah ada dan bukan file.")
        else:
            files.append(FilePlan(oid, dest, "create", sha))
            plan.rendered[dest] = content
    if locked:  # berkas versi lama yang tidak ada lagi di versi baru
        new_dests = {f.dest for f in files}
        for old in locked.files:
            if old.path in new_dests:
                continue
            target = analysis_root / old.path
            if not target.is_file():
                continue
            if locked.is_ejected or old.is_ejected:
                files.append(FilePlan(oid, old.path, "keep", old.sha256, "dilepas (eject); tidak dihapus"))
            elif old.is_pinned:
                files.append(FilePlan(oid, old.path, "keep", old.sha256, "ditahan (pin); tidak dihapus"))
            elif hashlib.sha256(target.read_bytes()).hexdigest() == old.sha256:
                files.append(FilePlan(oid, old.path, "delete", old.sha256, "tidak ada lagi di versi baru"))
            else:
                files.append(FilePlan(oid, old.path, "keep", old.sha256, "sudah diubah lokal; tidak dihapus"))
    wiring = (
        adapter.validate_wiring(_substitute_deep(install["wiring"], resolved, "wiring")).model_dump(mode="json")
        if install.get("wiring")
        else {}
    )
    return PlannedObject(
        ref=entry.ref,
        object_id=oid,
        namespace=entry.namespace,
        slug=entry.slug,
        version=entry.version,
        type=entry.type,
        title=entry.title,
        trust_level=entry.trust_level,
        manifest_sha256=_manifest_sha(db, entry),
        params=resolved,
        files=tuple(files),
        wiring=wiring,
        packages=tuple(install.get("packages", [])),
        dev_packages=tuple(install.get("dev_packages", [])),
        # hanya kunci wajib yang mempengaruhi kesehatan proyek; yang opsional cukup didokumentasikan
        env_keys=tuple(e["key"] for e in install.get("env_contract", []) if e.get("required", True)),
        has_migrations=bool(install.get("has_migrations")),
        auto_added=auto,
    )


def _upgrade_file(
    plan: Plan,
    oid: str,
    dest: str,
    content: bytes,
    sha: str,
    target: Path,
    old: LockedFileEntry,
    ejected: bool,
) -> FilePlan:
    """Keputusan per berkas saat upgrade: timpa hanya berkas yang belum diubah pengguna."""
    if not target.is_file():
        plan.rendered[dest] = content
        return FilePlan(oid, dest, "create", sha, "dihapus lokal; dibuat ulang dari versi baru")
    current = target.read_bytes()
    if current == content:
        return FilePlan(oid, dest, "unchanged", sha, "isi sudah sama dengan versi baru")
    if ejected or old.is_ejected:
        return FilePlan(oid, dest, "keep", old.sha256, "dilepas (eject); tidak ditimpa")
    if old.is_pinned:
        return FilePlan(oid, dest, "keep", old.sha256, "ditahan (pin); tidak ditimpa")
    if hashlib.sha256(current).hexdigest() == old.sha256:
        plan.rendered[dest] = content
        plan.previous[dest] = current
        return FilePlan(oid, dest, "update", sha)
    return FilePlan(oid, dest, "keep", old.sha256, "sudah diubah lokal; tidak ditimpa (versi baru berbeda)")


def _newer_entry(db: StateDB, oid: str, installed_version: str) -> CatalogEntry | None:
    """Versi stabil tertinggi di katalog yang lebih baru dari yang terpasang (None bila sudah terbaru)."""
    ns, slug = oid[1:].split("/")
    found = [e for e in search_objects(db, workspace=ns, all_versions=True) if e.slug == slug]
    if not found:
        return None
    best = max(found, key=lambda e: ("-" not in e.version, parse_version(e.version)))
    return best if parse_version(best.version) > parse_version(installed_version) else None


def plan_upgrade(
    db: StateDB,
    project_root: Path | str,
    adapter: StackAdapter,
    *,
    refs: Sequence[str] = (),
    params: Mapping[str, Any] | None = None,
    approved_hooks: Sequence[str] = (),
) -> Plan:
    """Rencana ``upgrade`` objek terpasang ke versi katalog yang lebih baru (kosong = semua yang punya versi baru).

    Pre-flight: kompatibilitas runtime/stack, ``requires``/``conflicts`` terhadap kondisi setelah upgrade, dan
    izin hook. Berkas yang sudah diubah pengguna tidak ditimpa (dilaporkan sebagai ``keep``).
    """
    root = Path(project_root).resolve()
    state = load_project_state(root)
    if not state.managed or state.recipe is None or state.lock is None:
        raise PlanError(f"{root} bukan proyek radian-kit (kit.yaml / kit.lock.toml tidak lengkap); jalankan 'init'.")
    locked = {f"@{o.namespace}/{o.slug}": o for o in state.lock.objects}
    wanted: list[str] = []
    for ref in refs:
        base = ref.rsplit("@", 1)[0] if ref.count("@") >= 2 else ref  # buang akhiran @versi
        match = [k for k in locked if k == base or k.split("/", 1)[1] == base]
        if len(match) != 1:
            raise PlanError(f"{ref} tidak terpasang di proyek ini." if not match else f"{ref} ambigu: {match}.")
        wanted.append(match[0])
    targets = wanted or sorted(locked)
    plan = Plan("change", str(root), adapter.name, project_name=state.recipe.project.name, is_upgrade=True)
    news: dict[str, CatalogEntry] = {}
    for oid in targets:
        entry = _newer_entry(db, oid, locked[oid].version)
        if entry is not None:
            news[oid] = entry
        elif wanted:
            plan.warnings.append(f"{oid} sudah di versi terbaru (v{locked[oid].version}).")
    if not news:
        plan.warnings.append("Semua objek terpasang sudah di versi terbaru.")
        _finalize(plan)
        return plan

    ctx = state.context()
    installed = {k: v for k, v in ctx.installed_by_id().items() if k not in news}
    res = Resolution()
    _check_entries(res, news, ctx, installed, set(approved_hooks), False)
    after = {**{k: v.version for k, v in installed.items()}, **{k: e.version for k, e in news.items()}}
    for oid, e in sorted(news.items()):  # requires terhadap kondisi setelah upgrade
        for req in e.manifest.get("requires", []):
            try:
                rid, spec = parse_requirement(req)
            except ValueError as exc:
                res.conflicts.append(Conflict("bad_requires", f"{oid}: {exc}", (oid,)))
                continue
            if rid not in after:
                res.missing.append(f"{rid}@{spec} (dibutuhkan {oid})")
            elif not spec.matches(after[rid]):
                res.conflicts.append(
                    Conflict("version_mismatch", f"{oid} butuh {rid}@{spec}, akan menjadi v{after[rid]}.", (oid, rid))
                )
    for oid, cur in sorted(installed.items()):  # objek lain yang requires-nya putus oleh upgrade ini
        try:
            reqs = get_object(db, f"{oid}@{cur.version}").manifest.get("requires", [])
        except CatalogError:
            continue
        for req in reqs:
            try:
                rid, spec = parse_requirement(req)
            except ValueError:
                continue
            if rid in news and not spec.matches(news[rid].version):
                res.conflicts.append(
                    Conflict(
                        "version_mismatch",
                        f"{oid} butuh {rid}@{spec}; upgrade ke v{news[rid].version} memutus prasyarat itu.",
                        (oid, rid),
                    )
                )
    plan.missing_deps = list(res.missing)
    plan.conflicts = list(res.conflicts)
    plan.blocked_hooks = list(res.blocked_hooks)
    recorded = {o.ref: o.params for o in state.recipe.objects}
    claimed: dict[str, str] = {}
    consumed: set[str] = set()
    if plan.ok:
        for oid, entry in news.items():
            old = locked[oid]
            given = {**(recorded.get(old.ref) or {}), **(params or {})}
            try:
                obj = _render_object(db, plan, root, adapter, entry, given, claimed, consumed, False, None, old)
            except PlanError as exc:
                plan.conflicts.append(Conflict("invalid_object", f"{entry.ref}: {exc}", (oid,)))
                continue
            try:
                old_install = get_object(db, old.ref).manifest["install"]
                had = set(old_install.get("packages", [])) | set(old_install.get("dev_packages", []))
            except CatalogError:
                had = set()
            obj = replace(
                obj,
                packages=tuple(p for p in obj.packages if p not in had),
                dev_packages=tuple(p for p in obj.dev_packages if p not in had),
            )
            plan.adds.append(obj)
            plan.removals.append(PlannedRemoval(oid, old.version, (), bool(old.wiring_snapshot), (), ()))
            plan.warnings.append(f"{oid}: v{old.version} -> v{entry.version}.")
    if plan.ok:
        _plan_wiring(plan, root, adapter, state)
    if plan.ok:
        plan.base_fingerprint = base_fingerprint(root, [f.dest for o in plan.adds for f in o.files])
    _finalize(plan)
    return plan


def _pkg_name(spec: str) -> str:
    return re.split(r"[\[<>=!~]", spec, maxsplit=1)[0].strip().lower()


def _plan_removals(
    db: StateDB, plan: Plan, root: Path, state: ProjectState, res_rm: Resolution, res_add: Resolution
) -> None:
    if not res_rm.requested or state.lock is None:
        return
    locked = {f"@{o.namespace}/{o.slug}": o for o in state.lock.objects}
    removed_manifest: dict[str, dict[str, Any]] = {}
    remaining_pkgs: set[str] = set()
    unknown_remaining = False
    for oid, o in locked.items():
        try:
            m = get_object(db, o.ref).manifest["install"]
        except CatalogError:
            if oid not in res_rm.requested:
                unknown_remaining = True
            m = None
        if oid in res_rm.requested:
            removed_manifest[oid] = m or {}
        elif m:
            remaining_pkgs |= {_pkg_name(p) for p in [*m.get("packages", []), *m.get("dev_packages", [])]}
    for added in plan.adds:
        remaining_pkgs |= {_pkg_name(p) for p in [*added.packages, *added.dev_packages]}

    for oid in res_rm.requested:
        o = locked[oid]
        files: list[FilePlan] = []
        for f in o.files:
            target = root / f.path
            if not target.is_file():
                files.append(FilePlan(oid, f.path, "unchanged", f.sha256, "sudah tidak ada"))
            elif o.is_ejected or f.is_ejected:
                files.append(FilePlan(oid, f.path, "keep", f.sha256, "dilepas (eject); tidak dihapus"))
            elif f.is_pinned:
                files.append(FilePlan(oid, f.path, "keep", f.sha256, "ditahan (pin); tidak dihapus"))
            elif hashlib.sha256(target.read_bytes()).hexdigest() == f.sha256:
                files.append(FilePlan(oid, f.path, "delete", f.sha256))
            else:
                files.append(FilePlan(oid, f.path, "keep", f.sha256, "sudah diubah lokal; tidak dihapus"))
        manifest = removed_manifest.get(oid) or {}
        pkgs = [_pkg_name(p) for p in manifest.get("packages", []) if _pkg_name(p) not in remaining_pkgs]
        dev_pkgs = [_pkg_name(p) for p in manifest.get("dev_packages", []) if _pkg_name(p) not in remaining_pkgs]
        if (pkgs or dev_pkgs) and unknown_remaining:
            plan.warnings.append(
                f"Paket {', '.join([*pkgs, *dev_pkgs])} tidak dicabut: manifest objek lain tidak bisa diperiksa."
            )
            pkgs, dev_pkgs = [], []
        if not manifest and (o.files or o.wiring_snapshot):
            plan.warnings.append(f"Manifest {o.ref} tidak ada di katalog; paketnya tidak dicabut otomatis.")
        plan.removals.append(
            PlannedRemoval(
                oid,
                o.version,
                tuple(files),
                bool(o.wiring_snapshot),
                tuple(pkgs),
                tuple(dev_pkgs),
                bool(manifest.get("has_migrations")),
            )
        )


def _plan_wiring(plan: Plan, analysis_root: Path, adapter: StackAdapter, state: ProjectState) -> None:
    """Simulasikan seluruh operasi wiring berurutan pada salinan berkas registry agar diff akurat."""
    ops: list[tuple[str, str, Any]] = [("revert", r.object_id, None) for r in plan.removals if r.has_wiring]
    ops += [("apply", o.object_id, adapter.validate_wiring(o.wiring)) for o in plan.adds if o.wiring]
    if not ops:
        return
    try:
        touched: dict[str, str | None] = {}
        for op, oid, spec in ops:  # lintasan 1: cari berkas yang mungkin tersentuh
            dry = (
                adapter.revert_wiring(analysis_root, oid, dry_run=True)
                if op == "revert"
                else adapter.apply_wiring(analysis_root, oid, spec, dry_run=True)
            )
            for ch in dry.changes:
                touched[ch.path] = ch.before
        with tempfile.TemporaryDirectory(prefix="radian-kit-wiring-") as tmp_name:
            tmp = Path(tmp_name)
            for rel in touched:
                src = analysis_root / rel
                if src.is_file():
                    (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, tmp / rel)
            for op, oid, spec in ops:  # lintasan 2: terapkan berurutan di salinan
                if op == "revert":
                    adapter.revert_wiring(tmp, oid, dry_run=False)
                else:
                    adapter.apply_wiring(tmp, oid, spec, dry_run=False)
            changes = []
            for rel in sorted(touched):
                before = (analysis_root / rel).read_bytes().decode("utf-8") if (analysis_root / rel).is_file() else None
                after_path = tmp / rel
                if after_path.is_file():
                    after = after_path.read_bytes().decode("utf-8")
                    if after != before:
                        changes.append(FileChange(rel, before, after))
        plan.wiring_changes = FileDiffPlan(tuple(changes), dry_run=True)
    except AdapterError as exc:
        plan.conflicts.append(Conflict("wiring", str(exc)))


def _finalize(plan: Plan) -> None:
    seen: set[str] = set()
    for o in plan.adds:
        plan.packages_add += [p for p in o.packages if _pkg_name(p) not in seen and not seen.add(_pkg_name(p))]
    for o in plan.adds:
        plan.packages_dev_add += [p for p in o.dev_packages if _pkg_name(p) not in seen and not seen.add(_pkg_name(p))]
    plan.packages_remove = sorted({p for r in plan.removals for p in r.packages})
    plan.packages_dev_remove = sorted({p for r in plan.removals for p in r.dev_packages})
    plan.needs_migration = any(o.has_migrations for o in plan.adds)
    plan.env_keys = sorted({k for o in plan.adds for k in o.env_keys})

    steps: list[str] = []
    if plan.needs_migration:
        steps.append(
            "Komponen ini membawa tabel database baru — jalankan `uv run python manage.py migrate` "
            "(radian-kit tidak menjalankannya otomatis)."
        )
    if any(r.had_migrations for r in plan.removals):
        steps.append(
            "Fitur sudah dilepas dari aplikasi. Data tabel lama di database tetap disimpan aman; "
            "hapus manual melalui migrasi jika benar-benar tidak dibutuhkan."
        )
    if plan.env_keys:
        steps.append(f"Isi variabel lingkungan: {', '.join(plan.env_keys)} (di berkas .env; jangan di-commit).")
    kept = [f"{f.dest} ({f.reason})" for r in plan.removals for f in r.files if f.action == "keep"]
    kept += [f"{f.dest} ({f.reason})" for o in plan.adds for f in o.files if f.action == "keep"]
    if kept:
        steps.append("File berikut dibiarkan di proyek: " + "; ".join(kept) + ".")
    plan.next_steps = steps
    plan.human_summary = _summary(plan)
    plan.plan_id = compute_plan_id(plan)


def _summary(plan: Plan) -> str:
    lines: list[str] = []
    if plan.template:
        lines.append(f"Membuat proyek '{plan.project_name}' dari template {plan.template.title} ({plan.template.ref}).")
        if plan.template.kept:
            lines.append("Dipertahankan (berkas Anda, versi template dilewati): " + ", ".join(plan.template.kept) + ".")
        if plan.template.merged:
            lines.append(
                "Digabung (baris template yang belum ada ditambahkan): " + ", ".join(plan.template.merged) + "."
            )
    if plan.is_upgrade and plan.adds:
        names = ", ".join(f"{o.ref} (dari v{r.version})" for o, r in zip(plan.adds, plan.removals, strict=False))
        lines.append(f"Upgrade {len(plan.adds)} komponen: {names}.")
        updated = sum(1 for o in plan.adds for f in o.files if f.action == "update")
        if updated:
            lines.append(f"Memperbarui {updated} file salinan yang belum diubah (Anda bebas mengeditnya setelahnya).")
    elif plan.adds:
        names = ", ".join(f"{o.title} ({o.ref})" + (" [prasyarat otomatis]" if o.auto_added else "") for o in plan.adds)
        lines.append(f"Memasang {len(plan.adds)} komponen: {names}.")
    if plan.removals and not plan.is_upgrade:
        lines.append("Mencabut: " + ", ".join(f"{r.object_id}@{r.version}" for r in plan.removals) + ".")
    created = sum(1 for o in plan.adds for f in o.files if f.action == "create")
    if created:
        lines.append(f"Menyalin {created} file baru (Anda bebas mengeditnya).")
    deleted = len(plan.files_to_remove)
    if deleted:
        lines.append(f"Menghapus {deleted} file salinan yang belum diubah.")
    keeps = [f.dest for o in plan.adds for f in o.files if f.action == "keep"]
    if keeps:
        lines.append("Tidak ditimpa (diubah lokal/eject): " + ", ".join(keeps) + ".")
    if plan.wiring_changes.changed:
        lines.append("Memperbarui registry terkelola: " + ", ".join(plan.wiring_changes.paths) + ".")
    if plan.packages_add or plan.packages_dev_add:
        lines.append("Menambah paket: " + ", ".join([*plan.packages_add, *plan.packages_dev_add]) + ".")
    if plan.packages_remove or plan.packages_dev_remove:
        lines.append("Mencabut paket: " + ", ".join([*plan.packages_remove, *plan.packages_dev_remove]) + ".")
    for m in plan.missing_deps:
        lines.append(f"TIDAK BISA: prasyarat/objek tidak ditemukan — {m}.")
    for c in plan.conflicts:
        lines.append(f"BENTROK ({c.kind}): {c.message}")
    for h in plan.blocked_hooks:
        lines.append(f"DIBLOKIR: {h} meminta hook eksekusi dan butuh persetujuan eksplisit.")
    for w in plan.warnings:
        lines.append(f"Catatan: {w}")
    if not lines:
        lines.append("Tidak ada perubahan.")
    return "\n".join(lines)
