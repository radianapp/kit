"""Siklus hidup komponen di proyek target: ``eject``, ``pin``/``unpin``, dan ``rollback`` sadar-Git.

- ``eject``: komponen (atau berkas tertentu) dilepas; sepenuhnya milik pengguna, tidak dilacak, ditimpa, atau dihapus.
- ``pin``/``unpin``: berkas tetap dilacak (``verify`` tetap memeriksanya) tetapi ``upgrade`` tidak menimpanya.
- ``rollback``: satu perintah mengembalikan operasi radian-kit terakhir (add/remove/upgrade/eject/pin) memakai riwayat
  Git, hanya bila aman: pohon kerja bersih sebelum operasi, titik kembali masih ada, dan berkas yang disentuh belum
  berubah sejak operasi.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from radian_kit.core.db import StateDB
from radian_kit.core.fsutil import replace_file
from radian_kit.core.gitutil import git_state, is_ancestor, show_file
from radian_kit.core.installer import rollback_info
from radian_kit.core.planner import LOCK_FILE, RECIPE_FILE, PlanError, load_project_state
from radian_kit.core.schemas import LockedObjectEntry, dump_lockfile

Mode = Literal["eject", "pin", "unpin"]
ROLLBACKABLE = ("add", "remove", "upgrade", "eject")


class LifecycleError(Exception):
    """Operasi siklus hidup ditolak atau gagal."""


@dataclass
class LifecycleResult:
    summary: str
    changed: list[str] = field(default_factory=list)
    event_id: int | None = None


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    replace_file(tmp, path)


def _project_id(db: StateDB, root: Path) -> int | None:
    row = db.conn.execute("SELECT id FROM managed_projects WHERE root_path = ?", (str(root),)).fetchone()
    return int(row[0]) if row else None


def _managed(root: Path):
    try:
        state = load_project_state(root)
    except PlanError as exc:
        raise LifecycleError(str(exc)) from exc
    if not state.managed or state.lock is None:
        raise LifecycleError(f"{root} bukan proyek radian-kit; jalankan 'init' dulu.")
    return state


def _find(lock_objects: list[LockedObjectEntry], ref: str) -> LockedObjectEntry:
    base = ref.rsplit("@", 1)[0] if ref.count("@") >= 2 else ref
    match = [o for o in lock_objects if f"@{o.namespace}/{o.slug}" == base or o.slug == base]
    if not match:
        raise LifecycleError(f"{ref} tidak terpasang di proyek ini.")
    if len(match) > 1:
        raise LifecycleError(f"{ref} ambigu: {[f'@{o.namespace}/{o.slug}' for o in match]}.")
    return match[0]


def set_file_state(
    db: StateDB, project_root: Path | str, ref: str, *, mode: Mode, files: list[str] | None = None, actor: str = "cli"
) -> LifecycleResult:
    """Eject/pin/unpin satu objek (semua berkasnya) atau berkas tertentu; hanya mengubah ``kit.lock.toml``."""
    root = Path(project_root).resolve()
    state = _managed(root)
    assert state.lock is not None
    obj = _find(state.lock.objects, ref)
    oid = f"@{obj.namespace}/{obj.slug}"
    by_path = {f.path: f for f in obj.files}
    unknown = [f for f in (files or []) if f not in by_path]
    if unknown:
        raise LifecycleError(f"Berkas bukan milik {oid}: {', '.join(unknown)}.")
    targets = list(files or by_path)
    changed: list[str] = []
    if mode == "eject":
        if files:
            for p in targets:
                if not by_path[p].is_ejected and not obj.is_ejected:
                    by_path[p].is_ejected = True
                    by_path[p].is_pinned = False
                    changed.append(p)
        elif not obj.is_ejected:
            obj.is_ejected = True
            changed = list(by_path) or [oid]
    else:
        if obj.is_ejected:
            raise LifecycleError(f"{oid} sudah dilepas (eject); pin/unpin tidak berlaku.")
        want = mode == "pin"
        for p in targets:
            f = by_path[p]
            if f.is_ejected:
                raise LifecycleError(f"{p} sudah dilepas (eject); pin/unpin tidak berlaku.")
            if f.is_pinned != want:
                f.is_pinned = want
                changed.append(p)
    if not changed:
        return LifecycleResult(f"Tidak ada perubahan: {oid} sudah dalam keadaan itu.")

    pre = git_state(root)
    _atomic_write(root / LOCK_FILE, dump_lockfile(state.lock).encode())
    label = {"eject": "Eject", "pin": "Pin", "unpin": "Unpin"}[mode]
    summary = f"{label} {oid}: {len(changed)} berkas."
    with db.transaction():
        pid = _project_id(db, root)
        if mode == "eject" and not files and pid is not None:
            db.conn.execute(
                "UPDATE installed_objects SET is_ejected = 1 WHERE project_id = ? AND object_ref = ?", (pid, oid)
            )
        event = db.add_audit_event(
            actor=actor,
            action="eject",  # pin/unpin dicatat dalam keluarga 'eject' (kunci kepemilikan berkas); lihat detail.mode
            status="success",
            summary=summary,
            project_id=pid,
            detail={
                "mode": mode,
                "ref": oid,
                "files": changed,
                "rollback": rollback_info(root, [LOCK_FILE], pre),
            },
        )
    return LifecycleResult(summary, changed, event)


# =============================================================================
# Rollback sadar-Git
# =============================================================================


@dataclass
class RollbackPlan:
    event_id: int | None = None
    action: str = ""
    summary: str = ""
    head: str = ""
    restore: list[str] = field(default_factory=list)
    delete: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.blocked and self.event_id is not None

    @property
    def human_summary(self) -> str:
        if self.blocked:
            return "Rollback DITOLAK: " + "; ".join(self.blocked) + "."
        lines = [f"Mengembalikan operasi #{self.event_id} ({self.action}): {self.summary}"]
        if self.restore:
            lines.append("Dipulihkan dari Git: " + ", ".join(self.restore) + ".")
        if self.delete:
            lines.append("Dihapus (belum ada sebelum operasi): " + ", ".join(self.delete) + ".")
        return "\n".join(lines)


def _sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def plan_rollback(db: StateDB, project_root: Path | str, *, force: bool = False) -> RollbackPlan:
    """Rencana rollback operasi terakhir; ``force`` mengabaikan perubahan berkas sejak operasi (tetap perlu Git)."""
    root = Path(project_root).resolve()
    _managed(root)
    plan = RollbackPlan()
    pid = _project_id(db, root)
    if pid is None:
        plan.blocked.append("proyek belum tercatat di state.db (belum pernah diubah lewat radian-kit di mesin ini)")
        return plan
    event = None
    for row in db.list_audit_events(pid):
        if row["action"] in ("verify", "rollback", "harvest") or row["status"] != "success":
            continue
        event = row
        break
    if event is None:
        plan.blocked.append("tidak ada operasi yang bisa dikembalikan")
        return plan
    plan.event_id, plan.action, plan.summary = int(event["id"]), event["action"], event["summary"]
    if event["action"] not in ROLLBACKABLE:
        plan.blocked.append(f"operasi terakhir ({event['action']}) tidak bisa di-rollback; hapus folder atau 'detach'")
        return plan
    rb = (json.loads(event["detail_json"]) or {}).get("rollback") or {}
    if not rb.get("git"):
        plan.blocked.append("operasi dicatat tanpa Git (proyek bukan repo Git atau belum ada commit)")
        return plan
    if not rb.get("clean"):
        plan.blocked.append("pohon kerja tidak bersih saat operasi (ada perubahan belum di-commit)")
        return plan
    if git_state(root) is None:
        plan.blocked.append("folder ini bukan repo Git (atau git tidak tersedia)")
        return plan
    plan.head = str(rb["head"])
    if not is_ancestor(root, plan.head):
        plan.blocked.append(f"commit titik kembali {plan.head[:10]} tidak ada di riwayat saat ini")
        return plan
    drifted = [p for p, sha in rb.get("post", {}).items() if _sha(root / p) != sha]
    if drifted and not force:
        names = ", ".join(sorted(drifted))
        plan.blocked.append(f"berkas berubah sejak operasi: {names} (gunakan --force bila yakin)")
        return plan
    for rel in sorted(rb.get("post", {})):
        before = show_file(root, plan.head, rel)
        current = root / rel
        if before is None:
            if current.is_file():
                plan.delete.append(rel)
        elif _sha(current) != hashlib.sha256(before).hexdigest():
            plan.restore.append(rel)
    return plan


def apply_rollback(db: StateDB, project_root: Path | str, plan: RollbackPlan, *, actor: str = "cli") -> LifecycleResult:
    root = Path(project_root).resolve()
    if not plan.ok:
        raise LifecycleError(plan.human_summary)
    saved: dict[Path, bytes | None] = {}
    try:
        for rel in plan.restore:
            target = root / rel
            saved[target] = target.read_bytes() if target.is_file() else None
            blob = show_file(root, plan.head, rel)
            if blob is None:
                raise LifecycleError(f"{rel} tidak ada di commit {plan.head[:10]}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write(target, blob)
        for rel in plan.delete:
            target = root / rel
            saved[target] = target.read_bytes() if target.is_file() else None
            target.unlink(missing_ok=True)
    except Exception:
        for p, data in saved.items():  # pulihkan keadaan sebelum rollback
            if data is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(data)
        raise
    state = load_project_state(root)
    with db.transaction():
        pid = _project_id(db, root)
        if pid is not None and state.lock is not None:
            for row in db.list_installed_objects(pid):
                db.remove_installed_object(pid, row["object_ref"])
            for o in state.lock.objects:
                db.add_installed_object(
                    pid,
                    f"@{o.namespace}/{o.slug}",
                    o.version,
                    files_checksum={f.path: f.sha256 for f in o.files},
                    wiring_snapshot=o.wiring_snapshot,
                    is_ejected=o.is_ejected,
                )
        db.conn.execute("UPDATE audit_events SET status = 'rolled_back' WHERE id = ?", (plan.event_id,))
        event = db.add_audit_event(
            actor=actor,
            action="rollback",
            status="success",
            summary=f"Rollback operasi #{plan.event_id} ({plan.action}).",
            project_id=pid,
            detail={"event_id": plan.event_id, "restored": plan.restore, "deleted": plan.delete, "head": plan.head},
        )
    return LifecycleResult(plan.human_summary, [*plan.restore, *plan.delete], event)


__all__ = [
    "LOCK_FILE",
    "RECIPE_FILE",
    "LifecycleError",
    "LifecycleResult",
    "RollbackPlan",
    "apply_rollback",
    "plan_rollback",
    "set_file_state",
]
