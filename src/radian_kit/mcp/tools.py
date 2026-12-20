"""Enam tool MCP lokal. Semuanya memanggil Core yang sama dengan CLI/Visual Board; tidak ada akses shell bebas.

Setiap hasil berupa dict JSON dengan ``status`` (``ok`` | ``blocked`` | ``error``) dan ``human_summary``.
``apply_project`` hanya menerima ``plan_id`` yang dihasilkan ``plan_project`` pada sesi ini untuk proyek yang sama.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from radian_kit.adapters.base import AdapterError, get_adapter
from radian_kit.core import agents_sync as ag
from radian_kit.core import design_md as dm
from radian_kit.core import installer as inst
from radian_kit.core import planner as pl
from radian_kit.core import workspaces as ws
from radian_kit.core.db import DatabaseError, StateDB
from radian_kit.core.verifier import verify_project

ToolFn = Callable[[StateDB, dict[str, Any]], dict[str, Any]]

DOMAIN_ERRORS: tuple[type[Exception], ...] = (
    pl.PlanError,
    inst.InstallError,
    ws.CatalogError,
    ws.WorkspaceError,
    dm.DesignMdError,
    ag.AgentsSyncError,
    AdapterError,
    DatabaseError,
)
OBJECT_TYPES = ["template", "package", "ui-copy", "command", "utility"]


class ToolError(Exception):
    """Masukan tool tidak valid atau operasi ditolak; ``status`` = ``error`` atau ``blocked``."""

    def __init__(self, message: str, status: str = "error"):
        super().__init__(message)
        self.status = status


def _str(args: dict[str, Any], key: str, *, required: bool = False, maxlen: int = 4096) -> str | None:
    value = args.get(key)
    if value is None or value == "":
        if required:
            raise ToolError(f"Argumen '{key}' wajib diisi.")
        return None
    if not isinstance(value, str) or len(value) > maxlen or "\x00" in value:
        raise ToolError(f"Argumen '{key}' harus berupa teks (maks {maxlen} karakter).")
    return value


def _refs(args: dict[str, Any], key: str) -> list[str]:
    value = args.get(key, [])
    if (
        not isinstance(value, list)
        or len(value) > 50
        or not all(isinstance(v, str) and 0 < len(v) < 200 for v in value)
    ):
        raise ToolError(f"Argumen '{key}' harus berupa daftar ref teks (maks 50).")
    return list(value)


def _bool(args: dict[str, Any], key: str) -> bool:
    value = args.get(key, False)
    if not isinstance(value, bool):
        raise ToolError(f"Argumen '{key}' harus true/false.")
    return value


def _params(args: dict[str, Any]) -> dict[str, Any]:
    value = args.get("params", {})
    if not isinstance(value, dict) or len(value) > 100 or not all(isinstance(k, str) for k in value):
        raise ToolError("Argumen 'params' harus berupa objek kunci→nilai.")
    return value


def _project_root(args: dict[str, Any]) -> Path:
    raw = _str(args, "project_path", required=True)
    assert raw is not None
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        raise ToolError(f"Folder proyek tidak ditemukan: {raw}")
    return root


def _managed(root: Path) -> pl.ProjectState:
    state = pl.load_project_state(root)
    if not state.managed or state.recipe is None:
        raise ToolError(f"{root} bukan proyek radian-kit (tidak ada kit.yaml / kit.lock.toml).")
    if not state.recipe.ai.mcp_enabled:
        raise ToolError("MCP dimatikan untuk proyek ini (kit.yaml: ai.mcp_enabled=false).", "blocked")
    return state


class PlanStore:
    def __init__(self, limit: int = 32):
        self._plans: OrderedDict[str, pl.Plan] = OrderedDict()
        self._limit = limit
        self._lock = threading.Lock()

    def put(self, plan: pl.Plan) -> None:
        with self._lock:
            self._plans[plan.plan_id] = plan
            while len(self._plans) > self._limit:
                self._plans.popitem(last=False)

    def get(self, plan_id: str) -> pl.Plan | None:
        with self._lock:
            return self._plans.get(plan_id)

    def drop(self, plan_id: str) -> None:
        with self._lock:
            self._plans.pop(plan_id, None)


class Tools:
    def __init__(self, plans: PlanStore | None = None):
        self.plans = plans or PlanStore()
        self.registry: dict[str, tuple[dict[str, Any], str, ToolFn]] = {
            "search_objects": (_SCHEMAS["search_objects"], "Cari objek katalog (read-only).", self.search_objects),
            "get_object_info": (_SCHEMAS["get_object_info"], "Detail satu objek (read-only).", self.get_object_info),
            "plan_project": (
                _SCHEMAS["plan_project"],
                "Rencanakan add/remove/upgrade (dry-run, tanpa mutasi).",
                self.plan_project,
            ),
            "apply_project": (
                _SCHEMAS["apply_project"],
                "Terapkan rencana; WAJIB plan_id dari plan_project dan konfirmasi pengguna.",
                self.apply_project,
            ),
            "verify_project": (
                _SCHEMAS["verify_project"],
                "Periksa kesehatan proyek (read-only).",
                self.verify_project,
            ),
            "get_design_md": (
                _SCHEMAS["get_design_md"],
                "Baca DESIGN.md proyek atau pratinjau objek.",
                self.get_design_md,
            ),
        }

    # -------------------------------------------------------------- katalog

    def search_objects(self, db: StateDB, args: dict[str, Any]) -> dict[str, Any]:
        query = _str(args, "query", maxlen=200) or ""
        category, workspace, type_ = _str(args, "category"), _str(args, "workspace"), _str(args, "type")
        if type_ is not None and type_ not in OBJECT_TYPES:
            raise ToolError(f"'type' harus salah satu dari {', '.join(OBJECT_TYPES)}.")
        entries = ws.search_objects(db, query, workspace=workspace, object_type=type_)
        items = [
            {
                "ref": e.ref,
                "title": e.title,
                "summary": e.summary,
                "type": e.type,
                "category": e.category,
                "trust_level": e.trust_level,
                "requires": e.manifest.get("requires", []),
                "ai_hint": e.manifest.get("usage", {}).get("ai_hint", ""),
            }
            for e in entries
            if not category or e.category == category
        ]
        return {"status": "ok", "human_summary": f"{len(items)} objek ditemukan.", "items": items}

    def get_object_info(self, db: StateDB, args: dict[str, Any]) -> dict[str, Any]:
        e = ws.get_object(db, _str(args, "ref", required=True) or "")
        m = e.manifest
        return {
            "status": "ok",
            "human_summary": f"{e.title} ({e.ref}): {e.summary}",
            "ref": e.ref,
            "title": e.title,
            "summary": e.summary,
            "type": e.type,
            "trust_level": e.trust_level,
            "parameters": m.get("parameters", []),
            "requires": m.get("requires", []),
            "conflicts": m.get("conflicts", []),
            "env_contract": m.get("install", {}).get("env_contract", []),
            "has_design_md": dm.has_design(e),
            "quick_start": m.get("usage", {}).get("quick_start", ""),
            "ai_hint": m.get("usage", {}).get("ai_hint", ""),
        }

    # -------------------------------------------------------------- proyek

    def plan_project(self, db: StateDB, args: dict[str, Any]) -> dict[str, Any]:
        root = _project_root(args)
        add, remove, upgrade = _refs(args, "add"), _refs(args, "remove"), _refs(args, "upgrade")
        upgrade_all = _bool(args, "upgrade_all")
        if not add and not remove and not upgrade and not upgrade_all:
            raise ToolError("Isi minimal satu ref di 'add', 'remove', atau 'upgrade' (atau upgrade_all=true).")
        if (upgrade or upgrade_all) and (add or remove):
            raise ToolError("Upgrade direncanakan terpisah dari add/remove; kirim dalam panggilan berbeda.")
        state = _managed(root)
        adapter = get_adapter(state.recipe.project.stack, project_root=root)  # type: ignore[union-attr]
        if upgrade or upgrade_all:
            plan = pl.plan_upgrade(db, root, adapter, refs=upgrade, params=_params(args))
        else:
            plan = pl.plan_change(db, root, adapter, add=add, remove=remove, params=_params(args))
        self.plans.put(plan)
        community = sorted(o.ref for o in plan.adds if o.trust_level == "community")
        data = plan.to_dict()
        return {
            "status": "ok" if plan.ok else "blocked",
            "human_summary": plan.human_summary,
            "plan_id": plan.plan_id,
            "missing_deps": data["missing_deps"],
            "conflicts": data["conflicts"],
            "blocked_hooks": data["blocked_hooks"],
            "files_to_add": data["files_to_add"],
            "files_to_remove": data["files_to_remove"],
            "wiring_changes": data["wiring_changes"],
            "needs_migration": plan.needs_migration,
            "community_objects": community,
            "requires_community_approval": bool(community),
            "next_steps": plan.next_steps,
        }

    def apply_project(self, db: StateDB, args: dict[str, Any]) -> dict[str, Any]:
        root = _project_root(args)
        plan_id = _str(args, "plan_id")
        if not plan_id:
            raise ToolError("apply_project menolak mutasi tanpa plan_id; panggil plan_project dulu.", "blocked")
        approve = _bool(args, "approve_community")
        state = _managed(root)
        plan = self.plans.get(plan_id)
        if plan is None:
            raise ToolError("plan_id tidak dikenal atau sudah dipakai; panggil plan_project lagi.", "blocked")
        if Path(plan.project_root).resolve() != root:
            raise ToolError("plan_id ini dibuat untuk proyek lain.", "blocked")
        if not plan.ok:
            raise ToolError("Rencana diblokir (prasyarat hilang / bentrok); tidak diterapkan.", "blocked")
        community = sorted(o.ref for o in plan.adds if o.trust_level == "community")
        if community and not approve:
            raise ToolError(
                "Objek Komunitas perlu persetujuan eksplisit pengguna: "
                + ", ".join(community)
                + ". Tanyakan pengguna lalu ulangi dengan approve_community=true.",
                "blocked",
            )
        adapter = get_adapter(state.recipe.project.stack, project_root=root)  # type: ignore[union-attr]
        try:
            result = inst.Installer(db, adapter).apply(plan, actor="mcp-agent")
        finally:
            self.plans.drop(plan_id)
        agents = ag.sync_agents_md(root)
        return {
            "status": "ok",
            "human_summary": result.human_summary,
            "lockfile_updated": result.lockfile_updated,
            "next_manual_steps": result.next_manual_steps,
            "agents_md": agents.action,
        }

    def verify_project(self, db: StateDB, args: dict[str, Any]) -> dict[str, Any]:
        root = _project_root(args)
        state = _managed(root)
        adapter = get_adapter(state.recipe.project.stack, project_root=root)  # type: ignore[union-attr]
        report = verify_project(root, adapter, db=db, actor="mcp-agent")
        d = report.to_dict()
        return {
            "status": "ok" if report.ok else "blocked",
            "health_status": report.health_status,
            "modified_files": d.get("modified_files", []),
            "missing_files": d.get("missing_files", []),
            "missing_env_keys": d.get("missing_env_keys", []),
            "wiring_ok": report.wiring_ok,
            "human_summary": report.human_summary,
            "agents_md_current": ag.is_current(root),
        }

    def get_design_md(self, db: StateDB, args: dict[str, Any]) -> dict[str, Any]:
        ref, path = _str(args, "ref"), _str(args, "project_path")
        if bool(ref) == bool(path):
            raise ToolError("Isi tepat satu: 'project_path' atau 'ref'.")
        if ref:
            data = dm.fragment_from_entry(db, ws.get_object(db, ref))
            merged = dm.merge_fragments("Pratinjau", [data])
            return {
                "status": "ok",
                "human_summary": f"Pratinjau DESIGN.md untuk {data.ref}.",
                "source": "catalog",
                "markdown": merged.block,
                "problems": [],
            }
        root = _project_root(args)
        _managed(root)
        file = root / dm.DESIGN_FILE
        if file.is_file():
            text = file.read_text(encoding="utf-8")
            problems = dm.validate_design_md(text)
            return {
                "status": "ok",
                "human_summary": "DESIGN.md proyek.",
                "source": "project",
                "markdown": text,
                "problems": problems,
            }
        merged, _ = dm.build_for_project(db, root)
        return {
            "status": "ok",
            "human_summary": "DESIGN.md belum ditulis; ini hasil gabungan objek terpasang (jalankan 'design sync').",
            "source": "generated",
            "markdown": merged.block,
            "problems": [],
        }

    # --------------------------------------------------------------- pemanggil

    def call(self, db: StateDB, name: str, args: dict[str, Any]) -> dict[str, Any]:
        entry = self.registry.get(name)
        if entry is None:
            return {"status": "error", "human_summary": f"Tool tidak dikenal: {name}"}
        if not isinstance(args, dict):
            return {"status": "error", "human_summary": "Argumen harus berupa objek JSON."}
        try:
            return entry[2](db, args)
        except ToolError as exc:
            return {"status": exc.status, "human_summary": str(exc)}
        except DOMAIN_ERRORS as exc:
            return {"status": "error", "human_summary": str(exc)}
        except Exception:  # jangan membocorkan jejak tumpukan ke agen
            return {"status": "error", "human_summary": "Terjadi kesalahan internal pada tool."}


def _schema(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


_TEXT = {"type": "string"}
_REFS = {"type": "array", "items": {"type": "string"}}
_SCHEMAS: dict[str, dict[str, Any]] = {
    "search_objects": _schema(
        {"query": _TEXT, "category": _TEXT, "workspace": _TEXT, "type": {"type": "string", "enum": OBJECT_TYPES}}
    ),
    "get_object_info": _schema({"ref": _TEXT}, ["ref"]),
    "plan_project": _schema(
        {
            "project_path": _TEXT,
            "add": _REFS,
            "remove": _REFS,
            "upgrade": _REFS,
            "upgrade_all": {"type": "boolean"},
            "params": {"type": "object"},
        },
        ["project_path"],
    ),
    "apply_project": _schema(
        {"project_path": _TEXT, "plan_id": _TEXT, "approve_community": {"type": "boolean"}},
        ["project_path", "plan_id"],
    ),
    "verify_project": _schema({"project_path": _TEXT}, ["project_path"]),
    "get_design_md": _schema({"project_path": _TEXT, "ref": _TEXT}),
}
