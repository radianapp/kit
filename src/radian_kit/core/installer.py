"""Installer 3 lapis deterministik: Copier (template), paket via adapter, Copy-Own ``[[ param ]]`` + SHA-256.

Mutasi hanya terjadi lewat ``Installer.apply(plan)``; ``plan_id`` + sidik jari dasar divalidasi ulang dan
kegagalan di tengah jalan dibatalkan (berkas dihapus/dipulihkan). Installer tidak pernah menjalankan
``manage.py migrate`` maupun ``DROP TABLE``.
"""

from __future__ import annotations

import contextlib
import hashlib
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from radian_kit import __version__
from radian_kit.adapters.base import StackAdapter
from radian_kit.core.db import StateDB
from radian_kit.core.fsutil import replace_file
from radian_kit.core.gitutil import GitState, git_state
from radian_kit.core.planner import (
    LOCK_FILE,
    RECIPE_FILE,
    SKIP_DIRS,
    Plan,
    PlanError,
    base_fingerprint,
    compute_plan_id,
    existing_entries,
    init_fingerprint,
    load_project_state,
    run_copier,
)
from radian_kit.core.schemas import (
    LockedFileEntry,
    LockedObjectEntry,
    LockedTemplate,
    ProjectLockfile,
    ProjectRecipe,
    RecipeObjectEntry,
    WorkspaceBinding,
    dump_lockfile,
)


class InstallError(Exception):
    """Penerapan rencana gagal atau ditolak."""


@dataclass
class ApplyResult:
    plan_id: str
    status: str
    lockfile_updated: bool
    human_summary: str
    next_manual_steps: list[str]
    files_written: list[str] = field(default_factory=list)
    files_removed: list[str] = field(default_factory=list)
    audit_event_id: int | None = None


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    replace_file(tmp, path)


class Installer:
    def __init__(self, db: StateDB, adapter: StackAdapter):
        self.db = db
        self.adapter = adapter
        self._actor = "cli"

    # ------------------------------------------------------------------ apply

    def apply(self, plan: Plan, *, actor: str = "cli") -> ApplyResult:
        root = Path(plan.project_root)
        self._actor = actor
        self._validate(plan, root, actor)
        undo = _Undo(root)
        git_pre = git_state(root) if plan.kind == "change" else None  # titik kembali untuk `kit rollback`
        try:
            self._execute(plan, root, undo)
        except Exception as exc:
            undo.rollback()
            self._audit(plan, root, actor, "failed", f"Gagal menerapkan: {exc}", {"plan_id": plan.plan_id})
            if isinstance(exc, InstallError):
                raise
            raise InstallError(f"Penerapan gagal dan dibatalkan: {exc}") from exc
        try:
            event_id = self._mirror(plan, root, actor, rollback_info(root, touched_paths(plan), git_pre))
        except Exception as exc:  # berkas proyek sudah benar; cermin DB bisa dibangun ulang lewat verify
            raise InstallError(f"Berkas proyek diperbarui tetapi pencatatan state.db gagal: {exc}") from exc
        return ApplyResult(
            plan_id=plan.plan_id,
            status="ok",
            lockfile_updated=True,
            human_summary=plan.human_summary,
            next_manual_steps=list(plan.next_steps),
            files_written=undo.written_rel(),
            files_removed=[f for f in plan.files_to_remove],
            audit_event_id=event_id,
        )

    def _validate(self, plan: Plan, root: Path, actor: str) -> None:
        if actor not in ("ui", "cli", "mcp-agent"):
            raise InstallError(f"actor tidak valid: {actor!r}")
        if not plan.ok:
            self._audit(plan, root, actor, "blocked", "Rencana diblokir.", {"plan_id": plan.plan_id})
            raise InstallError(
                "Rencana diblokir (prasyarat hilang / bentrok / hook belum disetujui); tidak diterapkan."
            )
        if compute_plan_id(plan) != plan.plan_id:
            raise InstallError("plan_id tidak cocok dengan isi rencana (rencana diubah atau rusak).")
        if plan.stack != self.adapter.name:
            raise InstallError(f"Rencana untuk stack '{plan.stack}', adapter '{self.adapter.name}'.")
        if plan.kind == "init":
            if root.exists() and not root.is_dir():
                raise InstallError(f"{root} bukan folder.")
            if (root / RECIPE_FILE).exists():
                raise InstallError(f"{root} sudah proyek radian-kit; buat rencana baru.")
            if init_fingerprint(root) != plan.base_fingerprint:
                raise InstallError("Isi folder berubah sejak rencana dibuat; buat rencana baru.")
        else:
            current = base_fingerprint(root, [f.dest for o in plan.adds for f in o.files])
            if current != plan.base_fingerprint:
                raise InstallError("Rencana kedaluwarsa: proyek berubah sejak rencana dibuat; buat rencana baru.")

    # --------------------------------------------------------------- eksekusi

    def _execute(self, plan: Plan, root: Path, undo: _Undo) -> None:
        if plan.kind == "init":
            assert plan.template is not None
            undo.prepare_init()
            self._copy_template(plan, root, undo)

        for obj in plan.adds:  # lapis 3: Copy-Own
            for f in obj.files:
                target = root / f.dest
                if f.action in ("update", "delete") and not target.resolve().is_relative_to(root.resolve()):
                    raise InstallError(f"Tujuan '{f.dest}' keluar dari root proyek.")
                if f.action == "update":  # upgrade: hanya berkas yang belum diubah pengguna (dicek ulang di sini)
                    undo.snapshot([target])
                    _atomic_write(target, plan.rendered[f.dest])
                    continue
                if f.action == "delete":
                    if target.is_file():
                        undo.deleted[target] = target.read_bytes()
                        target.unlink()
                    continue
                if f.action != "create":
                    continue
                if not target.resolve().is_relative_to(root.resolve()):
                    raise InstallError(f"Tujuan '{f.dest}' keluar dari root proyek.")
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with open(target, "xb") as fh:  # eksklusif: tidak pernah menimpa
                        fh.write(plan.rendered[f.dest])
                except FileExistsError:
                    raise InstallError(f"File '{f.dest}' sudah ada; tidak ditimpa.") from None
                undo.created.append(target)
        for rem in plan.removals:
            for f in rem.files:
                target = root / f.dest
                if f.action == "delete" and target.is_file():
                    undo.deleted[target] = target.read_bytes()
                    target.unlink()

        undo.snapshot([root / c.path for c in plan.wiring_changes.changes])
        for rem in plan.removals:
            if rem.has_wiring:
                self.adapter.revert_wiring(root, rem.object_id, dry_run=False)
        for obj in plan.adds:
            if obj.wiring:
                self.adapter.apply_wiring(root, obj.object_id, self.adapter.validate_wiring(obj.wiring), dry_run=False)

        undo.snapshot([root / RECIPE_FILE, root / LOCK_FILE])
        recipe, lock = self._build_state(plan, root)
        _atomic_write(
            root / RECIPE_FILE,
            yaml.safe_dump(
                recipe.model_dump(mode="json", exclude_none=True), sort_keys=False, allow_unicode=True
            ).encode(),
        )
        _atomic_write(root / LOCK_FILE, dump_lockfile(lock).encode())

        if (
            plan.packages_add or plan.packages_remove
        ):  # lapis 2: paket (terakhir; satu-satunya langkah tak bisa di-undo)
            self.adapter.sync_packages(plan.packages_add, plan.packages_remove, dev=False, dry_run=False)
        if plan.packages_dev_add or plan.packages_dev_remove:
            self.adapter.sync_packages(plan.packages_dev_add, plan.packages_dev_remove, dev=True, dry_run=False)

    def _copy_template(self, plan: Plan, root: Path, undo: _Undo) -> None:
        """Render template ke folder sementara lalu salin tanpa pernah menimpa berkas yang sudah ada."""
        tpl = plan.template
        assert tpl is not None
        tmp = Path(tempfile.mkdtemp(prefix="radian-kit-init-"))
        try:
            try:
                run_copier(tpl.source, tmp, tpl.answers)
            except PlanError as exc:
                raise InstallError(str(exc)) from exc
            for src in sorted(p for p in tmp.rglob("*") if p.is_file()):
                rel = src.relative_to(tmp).as_posix()
                if rel in tpl.kept:
                    continue
                target = root / rel
                if rel in tpl.merged:
                    undo.snapshot([target])
                    _merge_lines(target, src.read_text(encoding="utf-8"))
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with open(target, "xb") as fh:  # eksklusif: berkas pengguna tidak pernah ditimpa
                        fh.write(src.read_bytes())
                except FileExistsError:
                    raise InstallError(f"File '{rel}' sudah ada; tidak ditimpa.") from None
                undo.created.append(target)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _build_state(self, plan: Plan, root: Path) -> tuple[ProjectRecipe, ProjectLockfile]:
        state = load_project_state(root) if plan.kind == "change" else None
        now = datetime.now(UTC).replace(microsecond=0)
        removed = {r.object_id for r in plan.removals}
        template = plan.template

        if state is not None and state.recipe and state.lock:
            recipe, old_lock = state.recipe, state.lock
            locked_template = old_lock.template
            kept = [o for o in old_lock.objects if f"@{o.namespace}/{o.slug}" not in removed]
            recipe.objects = [e for e in recipe.objects if _id_of(e.ref) not in removed]
        else:
            assert template is not None
            recipe = ProjectRecipe.model_validate(
                {
                    "project": {
                        "name": plan.project_name,
                        "slug": _slug(plan.project_name),
                        "stack": plan.stack,
                        "runtime_version": getattr(self.adapter, "default_runtime", "6.1"),
                    },
                    "template": {"ref": template.ref, "answers": template.answers},
                }
            )
            locked_template = LockedTemplate(
                ref=template.ref, version=template.version, manifest_sha256=template.manifest_sha256
            )
            kept = []
            recipe.workspaces = [WorkspaceBinding(namespace=template.namespace, trust_level=template.trust_level)]  # type: ignore[arg-type]

        entries = list(kept)
        old_by_id = {f"@{x.namespace}/{x.slug}": x for x in state.lock.objects} if state and state.lock else {}
        for o in plan.adds:
            prev = old_by_id.get(f"@{o.namespace}/{o.slug}")
            ejected_files = {f.path for f in prev.files if f.is_ejected} if prev else set()
            pinned_files = {f.path for f in prev.files if f.is_pinned} if prev else set()
            entries.append(
                LockedObjectEntry(
                    ref=o.ref,
                    namespace=o.namespace,
                    slug=o.slug,
                    version=o.version,
                    type=o.type,  # type: ignore[arg-type]
                    trust_level=o.trust_level,  # type: ignore[arg-type]
                    manifest_sha256=o.manifest_sha256,
                    installed_at=now,
                    installed_by=self._actor,  # type: ignore[arg-type]
                    wiring_snapshot=o.wiring,
                    env_keys=list(o.env_keys),
                    files=[
                        LockedFileEntry(
                            path=f.dest,
                            sha256=f.sha256 or "",
                            is_ejected=f.dest in ejected_files,
                            is_pinned=f.dest in pinned_files,
                        )
                        for f in o.files
                        if f.action in ("create", "unchanged", "update", "keep")
                    ],
                    is_ejected=bool(prev and prev.is_ejected),
                )
            )
            recipe.objects.append(RecipeObjectEntry(ref=o.ref, params=o.params))
            if o.namespace not in {w.namespace for w in recipe.workspaces}:
                recipe.workspaces.append(WorkspaceBinding(namespace=o.namespace, trust_level=o.trust_level))  # type: ignore[arg-type]
        lock = ProjectLockfile(
            stack=plan.stack,
            generated_by=f"radian-kit {__version__}",
            generated_at=now,
            template=locked_template,
            objects=entries,
        )
        return recipe, lock

    # ----------------------------------------------------------- cermin SQLite

    def _mirror(self, plan: Plan, root: Path, actor: str, rollback: dict[str, Any] | None = None) -> int:
        db = self.db
        state = load_project_state(root)
        assert state.lock is not None and state.recipe is not None
        with db.transaction():
            row = db.conn.execute("SELECT id FROM managed_projects WHERE root_path = ?", (str(root),)).fetchone()
            pid = (
                int(row[0])
                if row
                else db.add_managed_project(
                    state.recipe.project.name, str(root), state.lock.template.ref, stack=plan.stack
                )
            )
            for rem in plan.removals:
                db.remove_installed_object(pid, rem.object_id)
            for o in plan.adds:
                db.remove_installed_object(pid, o.object_id)
                db.add_installed_object(
                    pid,
                    o.object_id,
                    o.version,
                    files_checksum={
                        f.dest: f.sha256 or "" for f in o.files if f.action in ("create", "unchanged", "update", "keep")
                    },
                    wiring_snapshot=o.wiring,
                )
            action = _action_of(plan)
            detail: dict[str, Any] = {
                "plan_id": plan.plan_id,
                "added": [o.ref for o in plan.adds],
                "removed": [f"{r.object_id}@{r.version}" for r in plan.removals],
                "files_added": plan.files_to_add,
                "files_removed": plan.files_to_remove,
                "packages_added": plan.packages_add + plan.packages_dev_add,
                "packages_removed": plan.packages_remove + plan.packages_dev_remove,
                "env_keys": plan.env_keys,
            }
            if rollback:
                detail["rollback"] = rollback
            return db.add_audit_event(
                actor=actor,
                action=action,
                status="success",
                summary=plan.human_summary.splitlines()[0],
                project_id=pid,
                detail=detail,
            )

    def _audit(self, plan: Plan, root: Path, actor: str, status: str, summary: str, detail: dict[str, Any]) -> None:
        row = self.db.conn.execute("SELECT id FROM managed_projects WHERE root_path = ?", (str(root),)).fetchone()
        action = _action_of(plan)
        with contextlib.suppress(Exception):  # audit tidak boleh menutupi galat asli
            self.db.add_audit_event(
                actor=actor,
                action=action,
                status=status,
                summary=summary[:300],
                project_id=int(row[0]) if row else None,
                detail=detail,
            )


def touched_paths(plan: Plan) -> list[str]:
    """Berkas yang disentuh operasi ``change`` (untuk catatan rollback)."""
    paths = {RECIPE_FILE, LOCK_FILE}
    for o in plan.adds:
        paths |= {f.dest for f in o.files if f.action in ("create", "update", "delete")}
    for r in plan.removals:
        paths |= {f.dest for f in r.files if f.action == "delete"}
    paths |= {c.path for c in plan.wiring_changes.changes}
    if plan.packages_add or plan.packages_dev_add or plan.packages_remove or plan.packages_dev_remove:
        paths |= {"pyproject.toml", "uv.lock"}
    return sorted(paths)


def rollback_info(root: Path, paths: list[str], pre: GitState | None) -> dict[str, Any]:
    """Catatan untuk ``rollback``: HEAD/kebersihan sebelum operasi dan sidik jari berkas sesudah operasi."""
    if pre is None:
        return {"git": False}
    post: dict[str, str | None] = {}
    for rel in paths:
        p = root / rel
        post[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    return {"git": True, "head": pre.head, "clean": pre.clean, "post": post}


def _action_of(plan: Plan) -> str:
    if plan.kind == "init":
        return "init"
    if plan.is_upgrade:
        return "upgrade"
    return "add" if plan.adds or not plan.removals else "remove"


def _merge_lines(target: Path, template_text: str) -> None:
    """Tambahkan baris template yang belum ada (mis. ``.env`` di ``.gitignore``) tanpa mengubah baris pengguna."""
    current = target.read_text(encoding="utf-8")
    have = {line.strip() for line in current.splitlines()}
    missing = [line for line in template_text.splitlines() if line.strip() and line.strip() not in have]
    if missing:
        sep = "" if not current or current.endswith("\n") else "\n"
        _atomic_write(target, (current + sep + "\n# radian-kit (template)\n" + "\n".join(missing) + "\n").encode())


class _Undo:
    """Catatan pembatalan: berkas baru dihapus, berkas lama dipulihkan.

    Untuk ``init`` di folder yang sudah berisi berkas, pembatalan hanya membuang apa yang belum ada sebelumnya
    (termasuk hasil sinkron paket); berkas/folder milik pengguna dan ``.git`` tidak pernah disentuh.
    """

    def __init__(self, root: Path):
        self.root = root
        self.created: list[Path] = []
        self.deleted: dict[Path, bytes] = {}
        self.snapshots: dict[Path, bytes | None] = {}
        self._init = False
        self._root_existed = root.exists()
        self._before_files: set[str] = set()
        self._before_dirs: set[str] = set()

    def prepare_init(self) -> None:
        self._init = True
        files, dirs = existing_entries(self.root)
        self._before_files, self._before_dirs = set(files), set(dirs)
        self.root.mkdir(parents=True, exist_ok=True)

    def snapshot(self, paths: list[Path]) -> None:
        for p in paths:
            self.snapshots.setdefault(p, p.read_bytes() if p.is_file() else None)

    def written_rel(self) -> list[str]:
        return sorted(p.relative_to(self.root).as_posix() for p in self.created)

    def rollback(self) -> None:
        if self._init and not self._root_existed:
            shutil.rmtree(self.root, ignore_errors=True)
            return
        if self._init:
            self._restore_snapshots()
            files, dirs = existing_entries(self.root)
            for rel in files:
                if rel not in self._before_files:
                    p = self.root / rel
                    p.unlink(missing_ok=True)  # existing_entries hanya memberi berkas/symlink
            for rel in sorted(dirs, key=lambda d: d.count("/"), reverse=True):
                p = self.root / rel
                if rel not in self._before_dirs and rel.split("/")[0] not in SKIP_DIRS:
                    shutil.rmtree(p, ignore_errors=True)
            return
        for p in self.created:
            p.unlink(missing_ok=True)
        for p, data in self.deleted.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        self._restore_snapshots()
        for p in self.created:
            p.with_name(p.name + ".tmp").unlink(missing_ok=True)

    def _restore_snapshots(self) -> None:
        for p, data in self.snapshots.items():
            if data is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(data)
            p.with_name(p.name + ".tmp").unlink(missing_ok=True)


def _id_of(ref: str) -> str:
    return ref.rsplit("@", 1)[0] if ref.count("@") == 2 else ref


def _slug(name: str) -> str:
    from radian_kit.core.planner import slugify

    return slugify(name)


# =============================================================================
# Pemeliharaan daftar proyek & audit
# =============================================================================


def detach_project(db: StateDB, project_root: Path | str) -> list[str]:
    """Lepas proyek dari radian-kit: hapus kit.yaml & kit.lock.toml (kode, registry, dan paket tetap)."""
    root = Path(project_root).resolve()
    removed = []
    for name in (RECIPE_FILE, LOCK_FILE):
        p = root / name
        if p.is_file():
            p.unlink()
            removed.append(name)
    if not removed:
        raise InstallError(f"{root} bukan proyek radian-kit (tidak ada kit.yaml / kit.lock.toml).")
    forget_project(db, root)
    return removed


def forget_project(db: StateDB, project_root: Path | str) -> bool:
    """Hapus proyek dari daftar lokal (cascade objek terpasang & audit); folder di disk tidak disentuh."""
    root = str(Path(project_root).resolve())
    row = db.conn.execute("SELECT id FROM managed_projects WHERE root_path = ?", (root,)).fetchone()
    if row is None:
        return False
    db.forget_project(int(row[0]))
    return True


def prune_audit(db: StateDB, *, older_than_days: int | None = None, delete_all: bool = False) -> int:
    """Pangkas riwayat audit lokal; kembalikan jumlah baris yang dihapus."""
    if delete_all == (older_than_days is not None):
        raise ValueError("Pilih tepat satu: older_than_days atau delete_all.")
    if delete_all:
        cur = db.conn.execute("DELETE FROM audit_events")
    else:
        assert older_than_days is not None
        if older_than_days < 0:
            raise ValueError("older_than_days tidak boleh negatif.")
        cutoff = (datetime.now(UTC) - timedelta(days=older_than_days)).isoformat(timespec="seconds")
        cur = db.conn.execute("DELETE FROM audit_events WHERE created_at < ?", (cutoff,))
    return cur.rowcount
