"""Verifier: checksum file salinan, kontrak env, wiring registry, dan status bahasa manusia."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from radian_kit.adapters.base import AdapterError, StackAdapter
from radian_kit.core.db import StateDB
from radian_kit.core.planner import PlanError, load_project_state

ENV_KEY_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")


@dataclass
class VerifyReport:
    health_status: str  # healthy | modified_local | needs_attention | missing
    modified_files: list[str] = field(default_factory=list)
    missing_files: list[str] = field(default_factory=list)
    missing_env_keys: list[str] = field(default_factory=list)
    wiring_ok: bool = True
    issues: list[str] = field(default_factory=list)
    object_status: dict[str, str] = field(default_factory=dict)
    human_summary: str = ""

    @property
    def ok(self) -> bool:
        return self.health_status in ("healthy", "modified_local")

    def to_dict(self) -> dict[str, Any]:
        return {
            "health_status": self.health_status,
            "modified_files": self.modified_files,
            "missing_files": self.missing_files,
            "missing_env_keys": self.missing_env_keys,
            "wiring_ok": self.wiring_ok,
            "issues": self.issues,
            "object_status": self.object_status,
            "human_summary": self.human_summary,
        }


def _env_key_names(path: Path) -> set[str]:
    """Hanya NAMA variabel dari berkas env; nilai tidak pernah dibaca ke memori hasil."""
    if not path.is_file():
        return set()
    names = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = ENV_KEY_LINE.match(line)
        if m:
            names.add(m.group(1))
    return names


def verify_project(
    project_root: Path | str,
    adapter: StackAdapter,
    *,
    db: StateDB | None = None,
    actor: str = "cli",
    env: Mapping[str, str] | None = None,
    env_files: Sequence[str] = (".env",),
) -> VerifyReport:
    root = Path(project_root).resolve()
    report = _check(root, adapter, env if env is not None else os.environ, env_files)
    if db is not None:
        _record(db, root, report, actor)
    return report


def _check(root: Path, adapter: StackAdapter, env: Mapping[str, str], env_files: Sequence[str]) -> VerifyReport:
    if not root.is_dir():
        return VerifyReport(
            "missing", issues=[f"Folder proyek tidak ditemukan: {root}"], human_summary="Folder proyek hilang."
        )
    try:
        state = load_project_state(root)
    except PlanError as exc:
        return VerifyReport("needs_attention", issues=[str(exc)], human_summary=f"Perlu perhatian: {exc}")
    if not state.managed or state.lock is None or state.recipe is None:
        msg = "kit.yaml / kit.lock.toml belum lengkap; proyek ini belum dikelola radian-kit."
        return VerifyReport("needs_attention", issues=[msg], human_summary=f"Perlu perhatian: {msg}")

    r = VerifyReport("healthy")
    for o in state.lock.objects:
        status = "Siap Dipakai"
        for f in o.files:
            if o.is_ejected or f.is_ejected:
                continue
            p = root / f.path
            if not p.is_file():
                r.missing_files.append(f.path)
                status = "Perlu Perhatian"
            elif hashlib.sha256(p.read_bytes()).hexdigest() != f.sha256:
                r.modified_files.append(f.path)
                if status == "Siap Dipakai":
                    status = "Ada Perubahan Lokal"
        r.object_status[o.ref] = status

    for o in state.lock.objects:  # wiring registry harus sama dengan snapshot di lock
        if not o.wiring_snapshot:
            continue
        oid = f"@{o.namespace}/{o.slug}"
        try:
            drift = adapter.apply_wiring(root, oid, adapter.validate_wiring(o.wiring_snapshot), dry_run=True)
        except (AdapterError, ValueError) as exc:
            r.wiring_ok = False
            r.issues.append(f"Wiring {oid}: {str(exc).splitlines()[0]}")
            r.object_status[o.ref] = "Perlu Perhatian"
            continue
        if drift.changed:
            r.wiring_ok = False
            r.issues.append(f"Registry tidak sesuai lockfile untuk {oid}: {', '.join(drift.paths)}")
            r.object_status[o.ref] = "Perlu Perhatian"

    locked = {f"@{o.namespace}/{o.slug}@{o.version}" for o in state.lock.objects}
    wanted = {e.ref for e in state.recipe.objects if e.enabled}
    for ref in sorted(wanted - locked):
        r.issues.append(f"{ref} ada di kit.yaml tetapi belum terpasang di kit.lock.toml.")
    for ref in sorted(locked - wanted):
        r.issues.append(f"{ref} ada di kit.lock.toml tetapi tidak ada di kit.yaml.")

    known = set(env)
    for name in env_files:
        known |= _env_key_names(root / name)
    r.missing_env_keys = sorted({k for o in state.lock.objects for k in o.env_keys if k not in known})

    for f in r.missing_files:
        r.issues.append(f"File hilang: {f}")
    if r.missing_files or r.issues or r.missing_env_keys or not r.wiring_ok:
        r.health_status = "needs_attention"
    elif r.modified_files:
        r.health_status = "modified_local"
    r.human_summary = _summary(r, len(state.lock.objects))
    return r


def _summary(r: VerifyReport, n: int) -> str:
    head = {
        "healthy": f"Siap Dipakai: {n} komponen utuh.",
        "modified_local": "Ada Perubahan Lokal: " + ", ".join(r.modified_files) + ".",
        "needs_attention": "Perlu Perhatian:",
        "missing": "Folder proyek hilang.",
    }[r.health_status]
    lines = [head]
    if r.health_status == "needs_attention":
        if r.modified_files:
            lines.append(f"- File diubah lokal: {', '.join(r.modified_files)}")
        lines += [f"- {i}" for i in r.issues]
        if r.missing_env_keys:
            lines.append(f"- Variabel lingkungan belum diisi: {', '.join(r.missing_env_keys)}")
    return "\n".join(lines)


def _record(db: StateDB, root: Path, report: VerifyReport, actor: str) -> None:
    row = db.conn.execute("SELECT id FROM managed_projects WHERE root_path = ?", (str(root),)).fetchone()
    if row is None:
        return
    pid = int(row[0])
    db.update_project_health(pid, report.health_status)
    db.add_audit_event(
        actor=actor,
        action="verify",
        status="success" if report.ok else "failed",
        summary=report.human_summary.splitlines()[0],
        project_id=pid,
        detail={
            "health_status": report.health_status,
            "modified_files": report.modified_files,
            "missing_files": report.missing_files,
            "missing_env_keys": report.missing_env_keys,
            "wiring_ok": report.wiring_ok,
        },
    )
