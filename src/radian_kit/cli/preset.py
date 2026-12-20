"""Perintah ``kit preset``: kelola paket Template Utama + komponen awal."""

from __future__ import annotations

import json
from typing import Annotated

import typer
from rich.table import Table

from radian_kit.cli.common import console, err_console, open_db
from radian_kit.core import presets

app = typer.Typer(help="Kelola preset proyek (Template Utama + komponen awal).", no_args_is_help=True)


def _fail(msg: str) -> typer.Exit:
    err_console.print(msg)
    return typer.Exit(1)


@app.command("list")
def list_cmd(
    ctx: typer.Context, as_json: Annotated[bool, typer.Option("--json", help="Keluaran JSON.")] = False
) -> None:
    """Tampilkan semua preset (bawaan + milik Anda)."""
    with open_db(ctx) as db:
        try:
            items = presets.list_presets(db)
        except presets.PresetError as exc:
            raise _fail(str(exc)) from exc
    if as_json:
        console.print_json(json.dumps([p.__dict__ for p in items], ensure_ascii=False))
        return
    t = Table(show_lines=False)
    for c in ("Id", "Sumber", "Template", "Komponen", "Ringkasan"):
        t.add_column(c)
    for p in items:
        t.add_row(
            p.id, "bawaan" if p.builtin else "milik saya", p.template or "-", ", ".join(p.slugs) or "-", p.summary
        )
    console.print(t)


@app.command("show")
def show_cmd(ctx: typer.Context, preset_id: Annotated[str, typer.Argument(metavar="ID")]) -> None:
    """Tampilkan satu preset beserta ref lengkap dari katalog."""
    with open_db(ctx) as db:
        try:
            p = presets.get_preset(db, preset_id)
            tpl, refs = presets.resolve(db, p)
        except presets.PresetError as exc:
            raise _fail(str(exc)) from exc
    console.print(f"{p.title} ({p.id}) - {'bawaan' if p.builtin else 'milik saya'}\n{p.summary}")
    console.print(f"Template: {tpl or '-'}")
    for r in refs:
        console.print(f"  + {r}")
    console.print(f"Pakai: kit init <folder|.> --preset {p.id}")


@app.command("save")
def save_cmd(
    ctx: typer.Context,
    preset_id: Annotated[str, typer.Argument(metavar="ID", help="Nama preset, mis. nata-budget.")],
    title: Annotated[str | None, typer.Option("--title", help="Judul tampilan (default: id).")] = None,
    summary: Annotated[str, typer.Option("--summary")] = "",
    template: Annotated[str | None, typer.Option("--template", "-t", help="Template Utama, mis. django-web.")] = None,
    add: Annotated[list[str] | None, typer.Option("--add", help="Komponen (boleh berulang).")] = None,
    from_preset: Annotated[str | None, typer.Option("--from", help="Salin dari preset lain lalu ubah.")] = None,
) -> None:
    """Buat atau ubah preset milik Anda (menimpa preset bawaan bila id sama)."""
    with open_db(ctx) as db:
        try:
            base = presets.get_preset(db, from_preset) if from_preset else None
            p = presets.Preset(
                preset_id,
                title or (base.title if base else preset_id),
                summary or (base.summary if base else ""),
                template if template is not None else (base.template if base else None),
                list(add) if add else (list(base.slugs) if base else []),
            )
            presets.save_preset(db, p)
            presets.resolve(db, p)  # peringatan dini bila ada komponen yang tidak ada di katalog
        except presets.PresetError as exc:
            raise _fail(str(exc)) from exc
    console.print(f"Preset '{preset_id}' disimpan di {presets.presets_file(db)}")


@app.command("remove")
def remove_cmd(ctx: typer.Context, preset_id: Annotated[str, typer.Argument(metavar="ID")]) -> None:
    """Hapus preset milik Anda."""
    with open_db(ctx) as db:
        try:
            presets.remove_preset(db, preset_id)
        except presets.PresetError as exc:
            raise _fail(str(exc)) from exc
    console.print(f"Preset '{preset_id}' dihapus.")
