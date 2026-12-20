"""Perintah proyek: ``init``, ``add``, ``remove``, ``verify``, ``detach``, ``projects forget``, ``audit prune``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from radian_kit.adapters.base import AdapterError, get_adapter
from radian_kit.cli.common import console, err_console, open_db
from radian_kit.core import installer as inst
from radian_kit.core import lifecycle as lc
from radian_kit.core import planner as pl
from radian_kit.core import presets
from radian_kit.core.validator import validate_object
from radian_kit.core.verifier import verify_project
from radian_kit.core.workspaces import CatalogError, get_object

projects_app = typer.Typer(help="Kelola daftar proyek lokal.", no_args_is_help=True)
audit_app = typer.Typer(help="Kelola riwayat audit lokal.", no_args_is_help=True)

ProjectOpt = Annotated[Path, typer.Option("--project", "-p", help="Folder proyek (default: folder saat ini).")]
ParamOpt = Annotated[list[str] | None, typer.Option("--param", help="Parameter objek: kunci=nilai (boleh berulang).")]
ApproveOpt = Annotated[
    list[str] | None, typer.Option("--approve-hooks", help="Setujui hook eksplisit untuk @ns/slug komunitas.")
]
DryRunOpt = Annotated[bool, typer.Option("--dry-run", help="Hanya tampilkan pratinjau; tidak mengubah apa pun.")]
YesOpt = Annotated[bool, typer.Option("--yes", "-y", help="Langsung terapkan tanpa konfirmasi.")]
DiffOpt = Annotated[bool, typer.Option("--diff", help="Tampilkan diff baris kode.")]
JsonOpt = Annotated[bool, typer.Option("--json", help="Keluaran JSON.")]


def _kv(items: list[str] | None, option: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items or []:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise typer.BadParameter(f"'{item}' harus berbentuk kunci=nilai", param_hint=option)
        out[key] = value
    return out


def _fail(message: str) -> typer.Exit:
    err_console.print(Text(f"Gagal: {message}", style="red"))
    return typer.Exit(1)


def _adapter(stack: str, root: Path):
    try:
        return get_adapter(stack, project_root=root)
    except AdapterError as exc:
        raise _fail(str(exc)) from exc


def _show(plan: pl.Plan, diff: bool, as_json: bool) -> None:
    if as_json:
        console.print_json(json.dumps(plan.to_dict()))
        return
    console.print(Text(plan.human_summary))
    for step in plan.next_steps:
        console.print(Text(f"Langkah lanjutan: {step}"))
    console.print(Text(f"plan_id: {plan.plan_id}", style="dim"))
    if diff:
        console.print(Text(plan.diff))


def _run(plan: pl.Plan, installer: inst.Installer, dry_run: bool, yes: bool, diff: bool, as_json: bool) -> None:
    _show(plan, diff, as_json)
    if not plan.ok:
        raise typer.Exit(1)
    if dry_run:
        return
    if not yes and not typer.confirm("Terapkan perubahan ini?"):
        raise typer.Abort()
    try:
        result = installer.apply(plan, actor="cli")
    except inst.InstallError as exc:
        raise _fail(str(exc)) from exc
    console.print(Text("Selesai. kit.yaml dan kit.lock.toml diperbarui.", style="green"))
    for step in result.next_manual_steps:
        console.print(Text(f"Langkah lanjutan: {step}"))


def init(
    ctx: typer.Context,
    path: Annotated[
        Path,
        typer.Argument(help="Folder proyek: baru, kosong, atau berisi dokumen Blueprint. . = folder aktif."),
    ],
    template: Annotated[
        str | None,
        typer.Option("--template", "-t", help="Template Utama (@official/django-web) atau nama preset (django)."),
    ] = None,
    preset: Annotated[
        str | None, typer.Option("--preset", "-P", help="Preset: Template Utama + komponen (lihat: kit preset list).")
    ] = None,
    name: Annotated[str | None, typer.Option("--name", help="Nama proyek (default: nama folder).")] = None,
    answer: Annotated[list[str] | None, typer.Option("--answer", help="Jawaban Copier: kunci=nilai.")] = None,
    add: Annotated[list[str] | None, typer.Option("--add", help="Objek awal yang langsung dipasang.")] = None,
    param: ParamOpt = None,
    approve_hooks: ApproveOpt = None,
    stack: Annotated[
        str | None, typer.Option("--stack", help="Stack proyek; bawaan: stack milik Template Utama.")
    ] = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
    diff: DiffOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Buat proyek baru dari Template Utama (+ objek awal)."""
    root = path.resolve()
    with open_db(ctx) as db:
        add = list(add or [])
        # `-t django` (tanpa @ dan cocok dengan nama preset) diperlakukan sebagai preset.
        if preset is None and template and not template.startswith("@"):
            try:
                is_preset = any(p.id == template for p in presets.list_presets(db))
            except presets.PresetError as exc:
                raise _fail(str(exc)) from exc
            if is_preset:
                preset, template = template, None
        if preset is not None:
            try:
                ptpl, prefs = presets.resolve(db, presets.get_preset(db, preset))
            except presets.PresetError as exc:
                raise _fail(str(exc)) from exc
            template = template or ptpl
            add = [*prefs, *(a for a in add if a not in prefs)]
        if not template:
            raise _fail("Template Utama wajib: pakai -t @official/django-web atau --preset <nama> (kit preset list).")
        if stack is None:  # stack mengikuti Template Utama (mis. @official/fastapi-api -> fastapi)
            try:
                stack = get_object(db, template).stack
            except CatalogError:
                stack = "django"  # galat template yang sebenarnya dilaporkan oleh plan_init
        adapter = _adapter(stack, root)
        try:
            plan = pl.plan_init(
                db,
                root,
                adapter,
                template=template,
                name=name or root.name,
                answers=_kv(answer, "--answer"),
                add=add,
                params=_kv(param, "--param"),
                approved_hooks=approve_hooks or [],
            )
        except pl.PlanError as exc:
            raise _fail(str(exc)) from exc
        _run(plan, inst.Installer(db, adapter), dry_run, yes, diff, as_json)


def _change(
    ctx: typer.Context,
    project: Path,
    add: list[str],
    remove: list[str],
    param: list[str] | None,
    approve: list[str] | None,
    dry_run: bool,
    yes: bool,
    diff: bool,
    as_json: bool,
) -> None:
    root = project.resolve()
    with open_db(ctx) as db:
        try:
            state = pl.load_project_state(root)
            if not state.managed or state.recipe is None:
                raise pl.PlanError(f"{root} bukan proyek radian-kit; jalankan 'init' dulu.")
            adapter = _adapter(state.recipe.project.stack, root)
            plan = pl.plan_change(
                db, root, adapter, add=add, remove=remove, params=_kv(param, "--param"), approved_hooks=approve or []
            )
        except pl.PlanError as exc:
            raise _fail(str(exc)) from exc
        _run(plan, inst.Installer(db, adapter), dry_run, yes, diff, as_json)


def add(
    ctx: typer.Context,
    refs: Annotated[list[str], typer.Argument(help="@namespace/slug[@versi] atau slug.")],
    project: ProjectOpt = Path("."),
    param: ParamOpt = None,
    approve_hooks: ApproveOpt = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
    diff: DiffOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Pasang objek (beserta prasyaratnya) ke proyek."""
    _change(ctx, project, refs, [], param, approve_hooks, dry_run, yes, diff, as_json)


def upgrade(
    ctx: typer.Context,
    refs: Annotated[
        list[str] | None,
        typer.Argument(help="@namespace/slug atau slug yang di-upgrade (kosong = semua yang punya versi baru)."),
    ] = None,
    project: ProjectOpt = Path("."),
    param: ParamOpt = None,
    approve_hooks: ApproveOpt = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
    diff: DiffOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Upgrade objek ke versi katalog terbaru (pre-flight kompatibilitas; berkas yang Anda ubah tidak ditimpa)."""
    root = project.resolve()
    with open_db(ctx) as db:
        try:
            state = pl.load_project_state(root)
            if not state.managed or state.recipe is None:
                raise pl.PlanError(f"{root} bukan proyek radian-kit; jalankan 'init' dulu.")
            adapter = _adapter(state.recipe.project.stack, root)
            plan = pl.plan_upgrade(
                db, root, adapter, refs=refs or [], params=_kv(param, "--param"), approved_hooks=approve_hooks or []
            )
        except pl.PlanError as exc:
            raise _fail(str(exc)) from exc
        if not plan.adds and plan.ok:
            _show(plan, diff, as_json)
            return
        _run(plan, inst.Installer(db, adapter), dry_run, yes, diff, as_json)


FileOpt = Annotated[
    list[str] | None, typer.Option("--file", "-f", help="Berkas tertentu milik objek (boleh berulang); kosong = semua.")
]


def _file_state(ctx: typer.Context, ref: str, project: Path, mode: str, files: list[str] | None) -> None:
    root = project.resolve()
    with open_db(ctx) as db:
        try:
            res = lc.set_file_state(db, root, ref, mode=mode, files=files)  # type: ignore[arg-type]
        except lc.LifecycleError as exc:
            raise _fail(str(exc)) from exc
    console.print(Text(res.summary, style="green" if res.changed else "yellow"))
    for path in res.changed[:20]:
        console.print(Text(f"  - {path}", style="dim"))


def eject(
    ctx: typer.Context,
    ref: Annotated[str, typer.Argument(help="@namespace/slug atau slug objek terpasang.")],
    project: ProjectOpt = Path("."),
    file: FileOpt = None,
) -> None:
    """Lepas objek (atau berkas) dari radian-kit: milik Anda sepenuhnya, tidak dilacak/ditimpa/dihapus lagi."""
    _file_state(ctx, ref, project, "eject", file)


def pin(
    ctx: typer.Context,
    ref: Annotated[str, typer.Argument(help="@namespace/slug atau slug objek terpasang.")],
    project: ProjectOpt = Path("."),
    file: FileOpt = None,
) -> None:
    """Tahan berkas di versi sekarang: tetap dilacak, tetapi `upgrade` tidak menimpanya."""
    _file_state(ctx, ref, project, "pin", file)


def unpin(
    ctx: typer.Context,
    ref: Annotated[str, typer.Argument(help="@namespace/slug atau slug objek terpasang.")],
    project: ProjectOpt = Path("."),
    file: FileOpt = None,
) -> None:
    """Lepas tahanan (pin) sehingga `upgrade` boleh memperbarui berkas lagi."""
    _file_state(ctx, ref, project, "unpin", file)


def rollback(
    ctx: typer.Context,
    project: ProjectOpt = Path("."),
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
    force: Annotated[bool, typer.Option("--force", help="Abaikan berkas yang berubah sejak operasi.")] = False,
) -> None:
    """Kembalikan operasi radian-kit terakhir (add/remove/upgrade/eject/pin) memakai riwayat Git."""
    root = project.resolve()
    with open_db(ctx) as db:
        try:
            plan = lc.plan_rollback(db, root, force=force)
        except lc.LifecycleError as exc:
            raise _fail(str(exc)) from exc
        console.print(Text(plan.human_summary))
        if not plan.ok:
            raise typer.Exit(1)
        if dry_run:
            return
        if not yes and not typer.confirm("Kembalikan perubahan ini?"):
            raise typer.Abort()
        try:
            lc.apply_rollback(db, root, plan)
        except lc.LifecycleError as exc:
            raise _fail(str(exc)) from exc
    console.print(Text("Selesai. Jalankan `uv sync` bila paket ikut berubah.", style="green"))


def validate(
    ctx: typer.Context,
    target: Annotated[str, typer.Argument(help="Ref objek (@namespace/slug[@versi]) atau folder objek yang diuji.")],
    base_template: Annotated[
        str | None,
        typer.Option("--base-template", help="Template Utama sandbox (bawaan: django-web / fastapi-api sesuai stack)."),
    ] = None,
    keep: Annotated[bool, typer.Option("--keep", help="Simpan folder sandbox (untuk diperiksa).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Uji objek di sandbox proyek kosong: manifest, pasang, verify, cabut bersih (proyek Anda tidak disentuh)."""
    with open_db(ctx) as db:
        report = validate_object(db, target, base_template=base_template, keep=keep)
    if as_json:
        console.print_json(json.dumps(report.to_dict()))
    else:
        console.print(Text(report.human_summary, style="green" if report.ok else "red"))
        if report.sandbox:
            console.print(Text(f"Sandbox disimpan di {report.sandbox}", style="dim"))
    if not report.ok:
        raise typer.Exit(1)


def remove(
    ctx: typer.Context,
    refs: Annotated[list[str], typer.Argument(help="@namespace/slug objek yang dicabut.")],
    project: ProjectOpt = Path("."),
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
    diff: DiffOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Cabut objek dari proyek (file yang diedit lokal tidak dihapus; data DB tidak disentuh)."""
    _change(ctx, project, [], refs, None, None, dry_run, yes, diff, as_json)


def verify(ctx: typer.Context, project: ProjectOpt = Path("."), as_json: JsonOpt = False) -> None:
    """Periksa kesehatan proyek: checksum file, wiring registry, dan kontrak env."""
    root = project.resolve()
    with open_db(ctx) as db:
        try:
            state = pl.load_project_state(root) if root.is_dir() else None
        except pl.PlanError:
            state = None
        stack = state.recipe.project.stack if state and state.recipe else "django"
        report = verify_project(root, _adapter(stack, root), db=db)
    if as_json:
        console.print_json(json.dumps(report.to_dict()))
    else:
        console.print(Text(report.human_summary))
    if not report.ok:
        raise typer.Exit(1)


def detach(ctx: typer.Context, project: ProjectOpt = Path("."), yes: YesOpt = False) -> None:
    """Lepas proyek dari radian-kit (hapus kit.yaml & kit.lock.toml; kode tetap berjalan normal)."""
    root = project.resolve()
    if not yes and not typer.confirm(f"Lepas {root} dari radian-kit?"):
        raise typer.Abort()
    with open_db(ctx) as db:
        try:
            removed = inst.detach_project(db, root)
        except inst.InstallError as exc:
            raise _fail(str(exc)) from exc
    console.print(Text(f"Dilepas: {', '.join(removed)} dihapus. Kode dan registry proyek tidak diubah."))


@projects_app.command("forget")
def projects_forget(ctx: typer.Context, project: Annotated[Path, typer.Argument()] = Path(".")) -> None:
    """Hapus proyek dari daftar lokal (folder di disk tidak disentuh)."""
    with open_db(ctx) as db:
        done = inst.forget_project(db, project)
    console.print(Text("Proyek dihapus dari daftar." if done else "Proyek tidak ada di daftar."))


@audit_app.command("prune")
def audit_prune(
    ctx: typer.Context,
    older_than_days: Annotated[
        int | None, typer.Option("--older-than-days", min=0, help="Hapus yang lebih tua.")
    ] = None,
    all_: Annotated[bool, typer.Option("--all", help="Hapus seluruh riwayat audit.")] = False,
) -> None:
    """Pangkas riwayat audit lokal (90 / 365 hari atau semua)."""
    if all_ == (older_than_days is not None):
        raise typer.BadParameter("Pilih tepat satu: --older-than-days N atau --all")
    with open_db(ctx) as db:
        n = inst.prune_audit(db, older_than_days=older_than_days, delete_all=all_)
    console.print(Text(f"{n} catatan audit dihapus."))
