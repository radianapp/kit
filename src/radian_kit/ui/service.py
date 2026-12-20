"""Lapisan layanan Visual Board: memanggil Core yang sama dengan CLI/MCP dan mengembalikan dict JSON.

Tidak ada logika bisnis baru di sini; hanya penerjemahan hasil Core ke bahasa manusia dan penjaga
``plan_id`` (rencana disimpan di memori server; ``apply`` menolak ``plan_id`` yang tidak dikenal).
"""

from __future__ import annotations

import secrets
import threading
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from radian_kit.adapters import ai_settings as ais
from radian_kit.adapters.base import AdapterError, get_adapter
from radian_kit.core import design_md as dm
from radian_kit.core import installer as inst
from radian_kit.core import object_files as of
from radian_kit.core import planner as pl
from radian_kit.core import presets as presets_mod
from radian_kit.core import workspaces as ws
from radian_kit.core.db import DatabaseError, StateDB
from radian_kit.core.verifier import verify_project
from radian_kit.ui.ai_service import AIService

STATUS_LABELS = {
    "healthy": "Siap Dipakai",
    "modified_local": "Sudah diubah lokal",
    "needs_attention": "Perlu Diperiksa",
    "missing": "Folder tidak ditemukan",
}
TAB_BY_TYPE = {
    "template": "Template Utama",
    "package": "Fitur",
    "ui-copy": "Halaman UI",
    "command": "Perintah",
    "utility": "Perintah",
}


class ServiceError(Exception):
    """Galat yang aman ditampilkan ke pengguna; ``status`` = kode HTTP."""

    def __init__(self, message: str, status: int = 400, code: str = "bad_request"):
        super().__init__(message)
        self.status, self.code = status, code


DOMAIN_ERRORS: tuple[type[Exception], ...] = (
    pl.PlanError,
    inst.InstallError,
    ws.CatalogError,
    ws.WorkspaceError,
    of.ObjectFilesError,
    ais.AISettingsError,
    dm.DesignMdError,
    AdapterError,
    DatabaseError,
)


class PlanStore:
    """Rencana terbaru yang bisa diterapkan; terbatas agar memori tidak tumbuh tanpa batas."""

    def __init__(self, limit: int = 32):
        self._plans: OrderedDict[str, pl.Plan] = OrderedDict()
        self._limit = limit
        self._lock = threading.Lock()

    def put(self, plan: pl.Plan) -> None:
        with self._lock:
            self._plans[plan.plan_id] = plan
            self._plans.move_to_end(plan.plan_id)
            while len(self._plans) > self._limit:
                self._plans.popitem(last=False)

    def get(self, plan_id: str) -> pl.Plan | None:
        with self._lock:
            return self._plans.get(plan_id)

    def drop(self, plan_id: str) -> None:
        with self._lock:
            self._plans.pop(plan_id, None)


class Service:
    def __init__(self, plans: PlanStore | None = None):
        self.plans = plans or PlanStore()
        self.ai = AIService()
        self.boot_id = secrets.token_hex(6)  # berubah tiap proses baru; dipakai auto-reload peramban

    # ------------------------------------------------------------------ proyek

    def projects(self, db: StateDB) -> dict[str, Any]:
        out = []
        for r in db.conn.execute("SELECT * FROM managed_projects ORDER BY name, id"):
            root = Path(r["root_path"])
            health = r["health_status"] if root.is_dir() else "missing"
            n = db.conn.execute("SELECT COUNT(*) FROM installed_objects WHERE project_id = ?", (r["id"],)).fetchone()[0]
            out.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "root_path": r["root_path"],
                    "template": r["base_template_ref"],
                    "stack": r["stack"],
                    "objects": n,
                    "health": health,
                    "health_label": STATUS_LABELS.get(health, health),
                    "last_verified_at": r["last_verified_at"],
                }
            )
        return {"projects": out}

    def _project(self, db: StateDB, pid: int) -> tuple[Any, Path]:
        row = db.get_managed_project(pid)
        if row is None:
            raise ServiceError("Proyek tidak ada di daftar.", 404, "project_not_found")
        root = Path(row["root_path"])
        if not root.is_dir():
            raise ServiceError(
                "Folder proyek tidak ditemukan — pilih lokasi baru atau hapus dari daftar.", 409, "project_missing"
            )
        return row, root

    def recipe(self, db: StateDB, pid: int) -> dict[str, Any]:
        """Keadaan papan = isi ``kit.yaml`` + ``kit.lock.toml`` (selalu dibaca ulang: sinkron 2 arah dengan CLI)."""
        _row, root = self._project(db, pid)
        state = pl.load_project_state(root)
        if not state.managed or state.recipe is None or state.lock is None:
            return {"project_id": pid, "managed": False, "template": None, "objects": []}
        locked = {o.ref: o for o in state.lock.objects}
        return {
            "project_id": pid,
            "managed": True,
            "name": state.recipe.project.name,
            "template": state.recipe.template.ref,
            "objects": [
                {"ref": e.ref, "params": e.params, "type": locked[e.ref].type if e.ref in locked else None}
                for e in state.recipe.objects
            ],
        }

    def _adapter(self, stack: str, root: Path):
        return get_adapter(stack, project_root=root)

    # ---------------------------------------------------------------- katalog

    def catalog(self, db: StateDB, *, workspace: str | None = None, q: str = "", category: str | None = None) -> dict:
        entries = ws.search_objects(db, q, workspace=workspace or None)
        items = []
        for e in entries:
            if category and e.category != category:
                continue
            items.append(
                {
                    "ref": e.ref,
                    "object_id": f"@{e.namespace}/{e.slug}",
                    "slug": e.slug,
                    "title": e.title,
                    "summary": e.summary,
                    "category": e.category,
                    "tab": TAB_BY_TYPE[e.type],
                    "type": e.type,
                    "trust": e.trust_level,
                    "trust_label": e.trust_label,
                    "edit_label": e.edit_label,
                    "tags": list(e.tags),
                    "has_design": dm.has_design(e),
                    "parameters": [
                        {k: p.get(k) for k in ("name", "label", "type", "default", "required")}
                        for p in e.manifest.get("parameters", [])
                    ],
                    "requires": e.manifest.get("requires", []),
                    "quick_start": e.manifest.get("usage", {}).get("quick_start", ""),
                }
            )
        cats = sorted({i["category"] for i in items})
        return {"objects": items, "categories": cats}

    def object_detail(self, db: StateDB, ref: str) -> dict[str, Any]:
        """Detail satu objek untuk panel Katalog: isi (nama file saja, bukan isi kode), prasyarat, dan cara mengubah."""
        try:
            entry = ws.get_object(db, ref)
            folder = pl.object_source_dir(db, entry)
        except (ws.CatalogError, pl.PlanError) as exc:
            raise ServiceError(str(exc), 404, "object_not_found") from exc
        m = entry.manifest
        inst_spec = m.get("install", {}) or {}
        wiring = inst_spec.get("wiring", {}) or {}
        usage = m.get("usage", {}) or {}
        if entry.trust_level == "local":
            how = "Objek milik Anda (@local): klik Buka Berkas & Kode, ubah, lalu Simpan. Katalog ikut diperbarui."
        else:
            how = (
                f"Objek dari @{entry.namespace} hanya bisa dibaca. Klik Salin ke @local & Ubah untuk membuat "
                "salinan milik Anda, lalu ubah salinannya."
            )
        return {
            "ref": entry.ref,
            "object_id": f"@{entry.namespace}/{entry.slug}",
            "title": entry.title,
            "summary": entry.summary,
            "type": entry.type,
            "trust_label": entry.trust_label,
            "edit_label": entry.edit_label,
            "category": entry.category,
            "folder": str(folder),
            "manifest_file": str(folder / "kit-object.yaml"),
            "files": [{"src": f.get("src"), "dest": f.get("dest")} for f in inst_spec.get("copy_files", [])],
            "template_source": inst_spec.get("copier_source"),
            "packages": [*inst_spec.get("packages", []), *inst_spec.get("dev_packages", [])],
            "wiring": {k: v for k, v in wiring.items() if v},
            "env": [e.get("key") for e in inst_spec.get("env_contract", []) if isinstance(e, dict)],
            "has_migrations": bool(inst_spec.get("has_migrations")),
            "requires": m.get("requires", []),
            "parameters": [
                {k: p.get(k) for k in ("name", "label", "type", "default", "required")} for p in m.get("parameters", [])
            ],
            "quick_start": usage.get("quick_start", ""),
            "ai_hint": usage.get("ai_hint", ""),
            "has_design": dm.has_design(entry),
            "how_to_edit": how,
            "editable": entry.trust_level == "local" and self._is_dir_ws(db, entry.namespace),
        }

    @staticmethod
    def _is_dir_ws(db: StateDB, namespace: str) -> bool:
        row = db.get_workspace(namespace)
        return bool(row) and row["source_type"] == "directory"

    # ------------------------------------------------------------ berkas objek

    def object_tree(self, db: StateDB, ref: str) -> dict[str, Any]:
        h = of.open_object(db, ref)
        return {"ref": h.entry.ref, "editable": h.editable, "reason": h.reason, **of.tree(h.folder)}

    def object_file(self, db: StateDB, ref: str, path: str) -> dict[str, Any]:
        h = of.open_object(db, ref)
        return {**of.read_file(h.folder, path), "editable": h.editable}

    def save_object_file(self, db: StateDB, ref: str, path: str, content: str) -> dict[str, Any]:
        if not isinstance(content, str):
            raise ServiceError("Isi berkas harus teks.")
        h = of.open_object(db, ref)
        saved = of.write_file(h, path, content)
        report = ws.sync_workspace(db, h.entry.namespace)
        return {
            **saved,
            "synced": True,
            "errors": [{"path": p, "message": m} for p, m in report.errors],
        }

    def fork_object(self, db: StateDB, ref: str, slug: str | None) -> dict[str, Any]:
        return of.fork(db, ref, slug or None)

    def create_object(
        self, db: StateDB, slug: str, object_type: str, title: str | None, workspace: str | None
    ) -> dict[str, Any]:
        if object_type not in ("template", "package", "ui-copy", "command", "utility"):
            raise ServiceError("Jenis objek tidak dikenal.")
        manifest = ws.new_object(
            db,
            slug,
            object_type=object_type,
            workspace=workspace or "local",
            title=title or None,  # type: ignore[arg-type]
        )
        namespace = (workspace or "local").lstrip("@")
        ws.sync_workspace(db, namespace)
        return {"ref": f"@{namespace}/{slug}@0.1.0", "folder": str(manifest.parent)}

    def design_preview(self, db: StateDB, ref: str) -> dict[str, Any]:
        entry = ws.get_object(db, ref)
        fragment = dm.fragment_from_entry(db, entry)
        merged = dm.merge_fragments("Pratinjau", [fragment])
        return {"ref": entry.ref, "markdown": merged.block, "conflicts": merged.conflicts}

    def presets(self, db: StateDB) -> dict[str, Any]:
        """Semua preset yang lengkap di katalog; ``missing`` berisi preset yang butuh objek yang belum terindeks."""
        out, missing = [], []
        for p in presets_mod.list_presets(db):
            try:
                tpl, refs = presets_mod.resolve(db, p)
            except presets_mod.PresetError:
                missing.append(p.id)
                continue
            out.append(
                {
                    "id": p.id,
                    "title": p.title,
                    "summary": p.summary,
                    "template": tpl,
                    "refs": refs,
                    "slugs": p.slugs,
                    "template_slug": p.template,
                    "builtin": p.builtin,
                }
            )
        return {"presets": out, "missing": missing}

    def save_preset(self, db: StateDB, body: dict[str, Any]) -> dict[str, Any]:
        try:
            presets_mod.save_preset(
                db,
                presets_mod.Preset(
                    str(body.get("id", "")).strip(),
                    str(body.get("title", "")),
                    str(body.get("summary", "")),
                    (body.get("template") or None),
                    [str(x) for x in body.get("slugs", [])],
                ),
            )
        except presets_mod.PresetError as exc:
            raise ServiceError(str(exc), 400, "invalid_preset") from exc
        return self.presets(db)

    def delete_preset(self, db: StateDB, preset_id: str) -> dict[str, Any]:
        try:
            presets_mod.remove_preset(db, preset_id)
        except presets_mod.PresetError as exc:
            raise ServiceError(str(exc), 404, "preset_not_found") from exc
        return self.presets(db)

    # ---------------------------------------------------------------- rencana

    def _publish(self, plan: pl.Plan) -> dict[str, Any]:
        self.plans.put(plan)
        data = plan.to_dict()
        communities = sorted({o.ref for o in plan.adds if o.trust_level == "community"})
        data["community_warning"] = (
            f"Objek dari workspace Komunitas akan dipasang: {', '.join(communities)}. Tinjau kodenya dulu."
            if communities
            else ""
        )
        data["empty"] = plan.kind == "change" and not plan.adds and not plan.removals
        data["diff"] = plan.diff
        return data

    def plan_change(
        self,
        db: StateDB,
        pid: int,
        *,
        add: Sequence[str] = (),
        remove: Sequence[str] = (),
        params: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        _row, root = self._project(db, pid)
        state = pl.load_project_state(root)
        if not state.managed or state.recipe is None:
            raise ServiceError("Proyek ini belum dikelola radian-kit.", 409, "not_managed")
        if not add and not remove:  # keadaan Empty modal pratinjau
            return {
                "empty": True,
                "status": "ok",
                "plan_id": "",
                "human_summary": "",
                "diff": "",
                "community_warning": "",
                "missing_deps": [],
                "conflicts": [],
                "blocked_hooks": [],
            }
        adapter = self._adapter(state.recipe.project.stack, root)
        plan = pl.plan_change(db, root, adapter, add=list(add), remove=list(remove), params=dict(params or {}))
        return self._publish(plan)

    def plan_init(
        self,
        db: StateDB,
        *,
        path: str,
        template: str,
        name: str | None = None,
        add: Sequence[str] = (),
        params: Mapping[str, Any] | None = None,
        stack: str | None = None,
    ) -> dict[str, Any]:
        if not path.strip():
            raise ServiceError("Lokasi proyek wajib diisi.")
        root = Path(path).expanduser().resolve()
        if stack is None:  # stack mengikuti Template Utama
            try:
                stack = ws.get_object(db, template).stack
            except ws.CatalogError:
                stack = "django"
        adapter = self._adapter(stack, root)
        plan = pl.plan_init(
            db, root, adapter, template=template, name=name or root.name, add=list(add), params=dict(params or {})
        )
        return self._publish(plan)

    def apply(self, db: StateDB, plan_id: str) -> dict[str, Any]:
        plan = self.plans.get(plan_id)
        if plan is None:
            raise ServiceError(
                "Rencana tidak dikenal atau sudah kedaluwarsa; buat Pratinjau Perubahan lagi.", 409, "unknown_plan"
            )
        adapter = self._adapter(plan.stack, Path(plan.project_root))
        try:
            result = inst.Installer(db, adapter).apply(plan, actor="ui")
        finally:
            self.plans.drop(plan_id)
        pid = db.conn.execute("SELECT id FROM managed_projects WHERE root_path = ?", (plan.project_root,)).fetchone()
        return {
            "status": result.status,
            "human_summary": result.human_summary,
            "next_steps": result.next_manual_steps,
            "project_id": pid[0] if pid else None,
            "agent_command": f'radian-kit verify -p "{plan.project_root}"',
        }

    # ------------------------------------------------------ kesehatan & audit

    def verify(self, db: StateDB, pid: int) -> dict[str, Any]:
        row, root = self._project(db, pid)
        adapter = self._adapter(row["stack"], root)
        report = verify_project(root, adapter, db=db, actor="ui")
        data = report.to_dict()
        data["health_label"] = STATUS_LABELS.get(report.health_status, report.health_status)
        data["empty"] = not report.object_status
        return data

    def audit(self, db: StateDB, pid: int) -> dict[str, Any]:
        if db.get_managed_project(pid) is None:
            raise ServiceError("Proyek tidak ada di daftar.", 404, "project_not_found")
        return {
            "events": [
                {
                    "id": r["id"],
                    "actor": r["actor"],
                    "action": r["action"],
                    "status": r["status"],
                    "summary": r["summary"],
                    "created_at": r["created_at"],
                }
                for r in db.list_audit_events(pid)
            ]
        }

    def forget(self, db: StateDB, pid: int) -> dict[str, Any]:
        row = db.get_managed_project(pid)
        if row is None:
            raise ServiceError("Proyek tidak ada di daftar.", 404, "project_not_found")
        inst.forget_project(db, row["root_path"])
        return {"status": "ok"}

    # -------------------------------------------------------------- workspace

    def workspaces(self, db: StateDB) -> dict[str, Any]:
        counts = {
            r["workspace_id"]: r["n"]
            for r in db.conn.execute("SELECT workspace_id, COUNT(*) AS n FROM kit_objects GROUP BY workspace_id")
        }
        return {
            "workspaces": [
                {
                    "namespace": r["namespace"],
                    "trust": r["trust_level"],
                    "trust_label": ws.TRUST_LABELS[r["trust_level"]],
                    "type": r["source_type"],
                    "source": r["source_uri"],
                    "path": r["source_uri"] if r["source_type"] == "directory" else None,
                    "objects": counts.get(r["id"], 0),
                    "last_synced_at": r["last_synced_at"],
                }
                for r in db.list_workspaces()
            ]
        }

    def sync_workspace(self, db: StateDB, namespace: str) -> dict[str, Any]:
        report = ws.sync_workspace(db, namespace)
        return {
            "namespace": namespace,
            "indexed": report.indexed,
            "added": report.added,
            "updated": report.updated,
            "removed": report.removed,
            "errors": [{"path": p, "message": m} for p, m in report.errors],
        }

    def add_workspace(self, db: StateDB, source: str, namespace: str | None, trust: str | None) -> dict[str, Any]:
        row = ws.add_workspace(db, source, namespace=namespace or None, trust_level=trust or None)
        return self.sync_workspace(db, row["namespace"])

    def mcp_config(self) -> dict[str, Any]:
        return {"mcpServers": {"radian-kit": {"command": "radian-kit", "args": ["mcp"]}}}
