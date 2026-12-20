"""``kit validate``: uji objek kit di sandbox proyek kosong tanpa menyentuh proyek atau ``state.db`` pengguna.

Alur (semua di folder sementara dengan ``state.db`` sementara):
manifest valid -> proyek dasar dari Template Utama -> rencana pasang (prasyarat otomatis) -> terapkan -> ``verify``
sehat -> cabut (objek + prasyarat otomatis) -> berkas/registry kembali seperti sebelum dipasang.
Paket (``uv add``) tidak dipasang di sandbox; hook tidak pernah dijalankan oleh installer.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from radian_kit.adapters.base import AdapterError, StackAdapter, get_adapter
from radian_kit.core.db import StateDB
from radian_kit.core.installer import Installer, InstallError
from radian_kit.core.planner import PlanError, plan_change, plan_init
from radian_kit.core.resolver import entry_id
from radian_kit.core.schemas import MANAGED_REGISTRY_FILES, load_kit_object
from radian_kit.core.verifier import verify_project
from radian_kit.core.workspaces import (
    MANIFEST_NAME,
    CatalogEntry,
    CatalogError,
    WorkspaceError,
    add_workspace,
    checkout_dir,
    discover_manifests,
    get_object,
    sync_workspace,
)

DEFAULT_BASE_TEMPLATE = "@official/django-web"
DEFAULT_BASE_TEMPLATES = {
    "django": DEFAULT_BASE_TEMPLATE,
    "fastapi": "@official/fastapi-api",
    "flutter": "@official/flutter-app",
}
REGISTRY_FILES = MANAGED_REGISTRY_FILES
# Registry dinormalkan saat wiring dicabut (isi setara, bukan byte-identik); diperiksa lewat penanda objek di bawah.
IGNORED_FOR_DIFF = ("kit.yaml", "kit.lock.toml", *REGISTRY_FILES)


@dataclass
class Step:
    name: str
    status: str  # ok | fail | warn | skip
    detail: str = ""


@dataclass
class ValidationReport:
    target: str
    ref: str = ""
    steps: list[Step] = field(default_factory=list)
    sandbox: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.steps) and not any(s.status == "fail" for s in self.steps)

    def add(self, name: str, status: str, detail: str = "") -> bool:
        self.steps.append(Step(name, status, detail))
        return status != "fail"

    @property
    def human_summary(self) -> str:
        icon = {"ok": "OK  ", "fail": "GAGAL", "warn": "CATAT", "skip": "LEWAT"}
        lines = [f"Validasi {self.ref or self.target}: {'LULUS' if self.ok else 'GAGAL'}"]
        lines += [f"  [{icon[s.status]}] {s.name}" + (f": {s.detail}" if s.detail else "") for s in self.steps]
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "ref": self.ref,
            "status": "ok" if self.ok else "failed",
            "steps": [{"name": s.name, "status": s.status, "detail": s.detail} for s in self.steps],
            "sandbox": self.sandbox,
        }


def _noop_runner(cmd: list[str], cwd: Path | None, timeout: int) -> tuple[int, str]:
    return 0, ""  # sandbox tidak memasang paket


def _make_adapter(stack: str, root: Path) -> StackAdapter:
    try:
        return get_adapter(stack, project_root=root, runner=_noop_runner, run_checks=False)
    except TypeError:  # adapter pihak ketiga tanpa opsi runner
        return get_adapter(stack, project_root=root)


def _tree(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            if rel not in IGNORED_FOR_DIFF and ".venv/" not in rel:
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def _mirror_workspaces(user_db: StateDB, sandbox_db: StateDB, report: ValidationReport) -> None:
    for ws in user_db.list_workspaces():
        ns = ws["namespace"]
        src = Path(ws["source_uri"]) if ws["source_type"] == "directory" else checkout_dir(user_db, ns)
        if not src.is_dir():
            report.add(f"workspace @{ns}", "warn", f"folder sumber tidak ada ({src}); dilewati")
            continue
        add_workspace(sandbox_db, str(src), namespace=ns, trust_level=ws["trust_level"])
        errors = sync_workspace(sandbox_db, ns).errors
        if errors:
            report.add(f"workspace @{ns}", "warn", f"{len(errors)} manifest tidak valid dilewati")


def _resolve_target(
    target: str, user_db: StateDB, sandbox_db: StateDB, report: ValidationReport
) -> CatalogEntry | None:
    path = Path(target).expanduser()
    if path.exists():
        folder = path.parent if path.is_file() else path
        folder = folder.resolve()
        manifests = discover_manifests(folder) if folder.is_dir() else []
        if not manifests:
            report.add("manifest", "fail", f"{MANIFEST_NAME} tidak ditemukan di {folder}")
            return None
        try:
            manifest = load_kit_object(manifests[0].read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            report.add("manifest", "fail", str(exc).splitlines()[0])
            return None
        existing = sandbox_db.get_workspace(manifest.namespace)
        if existing is None:
            try:
                add_workspace(sandbox_db, str(folder), namespace=manifest.namespace, trust_level="local")
            except WorkspaceError as exc:
                report.add("manifest", "fail", str(exc))
                return None
            errors = sync_workspace(sandbox_db, manifest.namespace).errors
            if errors:
                report.add("manifest", "fail", "; ".join(f"{rel}: {msg}" for rel, msg in errors))
                return None
        elif not Path(existing["source_uri"]).resolve().samefile(folder) and not folder.is_relative_to(
            Path(existing["source_uri"]).resolve()
        ):
            report.add(
                "manifest",
                "fail",
                f"namespace '{manifest.namespace}' sudah dipakai workspace lain; "
                "validasi lewat ref objek di workspace itu",
            )
            return None
        ref = f"@{manifest.namespace}/{manifest.slug}@{manifest.version}"
    else:
        ref = target
    try:
        entry = get_object(sandbox_db, ref)
    except CatalogError as exc:
        report.add("manifest", "fail", str(exc))
        return None
    report.ref = entry.ref
    report.add("manifest", "ok", f"{entry.ref} ({entry.type}, stack {entry.stack}) lolos validasi skema")
    return entry


def validate_object(
    user_db: StateDB, target: str, *, base_template: str | None = None, keep: bool = False
) -> ValidationReport:
    """Validasi ``target`` (ref ``@ns/slug[@versi]`` atau folder objek) di sandbox; milik pengguna tidak disentuh."""
    report = ValidationReport(target)
    tmp = Path(tempfile.mkdtemp(prefix="radian-kit-validate-"))
    report.sandbox = str(tmp) if keep else ""
    sandbox_db = StateDB(tmp / "home" / "state.db")
    try:
        _mirror_workspaces(user_db, sandbox_db, report)
        entry = _resolve_target(target, user_db, sandbox_db, report)
        if entry is None:
            return report
        _run_checks(sandbox_db, entry, tmp / "proj", base_template, report)
    except (PlanError, AdapterError, InstallError, WorkspaceError, CatalogError) as exc:
        report.add("galat tak terduga", "fail", str(exc).splitlines()[0])
    finally:
        sandbox_db.close()
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)
    return report


def _health(report: ValidationReport, name: str, root: Path, adapter: StackAdapter) -> bool:
    v = verify_project(root, adapter)
    problems = []
    if v.missing_files:
        problems.append("berkas hilang: " + ", ".join(v.missing_files))
    if v.modified_files:
        problems.append("berkas berubah: " + ", ".join(v.modified_files))
    if not v.wiring_ok:
        problems.append("wiring registry tidak cocok dengan snapshot")
    problems += [i for i in v.issues if "env" not in i.lower()]
    if problems:
        return report.add(name, "fail", "; ".join(problems))
    note = f"variabel env perlu diisi: {', '.join(v.missing_env_keys)}" if v.missing_env_keys else ""
    return report.add(name, "ok", note)


def _run_checks(
    db: StateDB, entry: CatalogEntry, root: Path, base_template: str | None, report: ValidationReport
) -> None:
    base_template = base_template or DEFAULT_BASE_TEMPLATES.get(entry.stack, DEFAULT_BASE_TEMPLATE)
    adapter = _make_adapter(entry.stack, root)
    installer = Installer(db, adapter)
    approve = [entry_id(entry), entry.ref]
    if entry.type == "template":
        plan = plan_init(db, root, adapter, template=entry.ref, name="Sandbox", approved_hooks=approve)
        if not report.add("rencana init template", "ok" if plan.ok else "fail", "" if plan.ok else plan.human_summary):
            return
        installer.apply(plan, actor="cli")
        report.add("terapkan init", "ok", f"{len(plan.files_to_add)} berkas")
        _health(report, "verify setelah init", root, adapter)
        report.add("cabut", "skip", "Template Utama tidak dicabut; hanya untuk init")
        return

    try:
        base = plan_init(db, root, adapter, template=base_template, name="Sandbox")
    except PlanError as exc:
        report.add("proyek dasar", "fail", str(exc))
        return
    if not report.add("proyek dasar", "ok" if base.ok else "fail", base_template if base.ok else base.human_summary):
        return
    installer.apply(base, actor="cli")
    before = _tree(root)

    plan = plan_change(db, root, adapter, add=[entry.ref], approved_hooks=approve)
    if entry.manifest["install"].get("hooks_policy") == "explicit-approval":
        report.add("hook", "warn", "objek meminta hook; disetujui di sandbox saja (installer tidak menjalankan hook)")
    if not report.add("rencana pasang", "ok" if plan.ok else "fail", "" if plan.ok else plan.human_summary):
        return
    prereq = [o.ref for o in plan.adds if o.auto_added]
    detail = f"{len(plan.files_to_add)} berkas baru, wiring: {', '.join(plan.to_dict()['wiring_changes']) or '-'}"
    if prereq:
        detail += f"; prasyarat otomatis: {', '.join(prereq)}"
    report.add("ringkasan rencana", "ok", detail)
    if plan.packages_add or plan.packages_dev_add:
        pkgs = ", ".join([*plan.packages_add, *plan.packages_dev_add])
        report.add("paket", "skip", f"tidak dipasang di sandbox: {pkgs}")
    installer.apply(plan, actor="cli")
    report.add("terapkan pasang", "ok")
    if not _health(report, "verify setelah pasang", root, adapter):
        return

    ids = [o.object_id for o in plan.adds]
    rm = plan_change(db, root, adapter, remove=ids)
    if not report.add("rencana cabut", "ok" if rm.ok else "fail", "" if rm.ok else rm.human_summary):
        return
    installer.apply(rm, actor="cli")
    after = _tree(root)
    leftovers = [
        f"{rel} masih memuat {oid}"
        for rel in REGISTRY_FILES
        if (root / rel).is_file()
        for oid in ids
        if oid in (root / rel).read_text(encoding="utf-8")
    ]
    if after == before and not leftovers:
        report.add("cabut bersih", "ok", "berkas kembali seperti sebelum dipasang dan registry tidak memuat objek lagi")
    elif leftovers:
        report.add("cabut bersih", "fail", "; ".join(leftovers))
    else:
        extra = sorted(set(after) - set(before))
        changed = sorted(p for p in before if p in after and before[p] != after[p])
        gone = sorted(set(before) - set(after))
        groups = (("sisa", extra), ("berubah", changed), ("hilang", gone))
        parts = [f"{label}: {', '.join(items)}" for label, items in groups if items]
        report.add("cabut bersih", "fail", "; ".join(parts))
    _health(report, "verify setelah cabut", root, adapter)
