"""Perintah ``radian-kit catalog search/info`` dan ``radian-kit new-object``."""

from __future__ import annotations

import json
from typing import Annotated

import typer
from rich.table import Table
from rich.text import Text

from radian_kit.cli.common import console, open_db
from radian_kit.core import workspaces as ws

app = typer.Typer(help="Jelajahi katalog objek lintas workspace.", no_args_is_help=True)

TYPES = ("template", "package", "ui-copy", "command", "utility")


@app.command("search")
def search(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Kata kunci (slug, judul, ringkasan, kategori, tag).")] = "",
    workspace: Annotated[str | None, typer.Option("--workspace", "-w", help="Batasi ke satu namespace.")] = None,
    type_: Annotated[str | None, typer.Option("--type", "-t", help="template|package|ui-copy|command|utility")] = None,
    stack: Annotated[str | None, typer.Option("--stack", help="Filter stack, mis. django.")] = None,
    all_versions: Annotated[bool, typer.Option("--all-versions", help="Tampilkan semua versi.")] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Keluaran JSON.")] = False,
) -> None:
    """Cari objek di semua workspace."""
    if type_ is not None and type_ not in TYPES:
        raise typer.BadParameter(f"harus salah satu dari {', '.join(TYPES)}", param_hint="--type")
    with open_db(ctx) as db:
        found = ws.search_objects(
            db, query, workspace=workspace, object_type=type_, stack=stack, all_versions=all_versions
        )
    if as_json:
        console.print_json(json.dumps([_summary(e) for e in found]))
        return
    if not found:
        console.print("Tidak ada objek yang cocok.")
        return
    table = Table("Ref", "Label", "Sifat", "Tipe", "Judul", "Ringkasan")
    for e in found:
        table.add_row(
            Text(e.ref), Text(e.trust_label), Text(e.edit_label), Text(e.type), Text(e.title), Text(e.summary)
        )
    console.print(table)


@app.command("info")
def info(
    ctx: typer.Context,
    ref: Annotated[str, typer.Argument(help="@namespace/slug[@versi] atau slug.")],
    as_json: Annotated[bool, typer.Option("--json", help="Keluaran JSON.")] = False,
) -> None:
    """Tampilkan detail satu objek: ringkasan, parameter, dependensi, dan env."""
    with open_db(ctx) as db:
        e = ws.get_object(db, ref)
    if as_json:
        console.print_json(json.dumps({**_summary(e), "manifest": e.manifest}))
        return
    m = e.manifest
    out = console.print
    out(Text(f"{e.title}  ({e.ref})", style="bold"))
    out(Text(e.summary))
    out(Text(f"Label: {e.trust_label} · {e.edit_label} · Tipe: {e.type} · Stack: {e.stack} · Kategori: {e.category}"))
    if e.tags:
        out(Text("Tag: " + ", ".join(e.tags)))
    out(Text(f"Penulis: {m['meta']['author']} · Lisensi: {m['meta']['license']}"))
    if m["requires"]:
        out(Text("Membutuhkan: " + ", ".join(m["requires"])))
    if m["conflicts"]:
        out(Text("Bentrok dengan: " + ", ".join(m["conflicts"])))
    if m["parameters"]:
        table = Table("Parameter", "Label", "Tipe", "Wajib", "Default", title="Parameter")
        for p in m["parameters"]:
            table.add_row(
                Text(p["name"]),
                Text(p["label"]),
                Text(p["type"]),
                Text("ya" if p["required"] else "tidak"),
                Text("" if p["default"] is None else str(p["default"])),
            )
        out(table)
    env = m["install"]["env_contract"]
    if env:
        out(Text("Variabel env: " + ", ".join(f"{v['key']}{'*' if v['required'] else ''}" for v in env)))
    if m["install"].get("has_migrations"):
        out(Text("Perhatian: objek ini membawa migrasi database (tidak dijalankan otomatis).", style="yellow"))
    out(Text("Cara pakai: " + m["usage"]["quick_start"].strip()))
    if m["usage"]["ai_hint"]:
        out(Text("Petunjuk AI: " + m["usage"]["ai_hint"]))


def new_object(
    ctx: typer.Context,
    slug: Annotated[str, typer.Argument(help="Slug objek, mis. audit-log.")],
    type_: Annotated[str, typer.Option("--type", "-t", help="template|package|ui-copy|command|utility")] = "package",
    workspace: Annotated[str, typer.Option("--workspace", "-w", help="Workspace direktori tujuan.")] = "local",
    title: Annotated[str | None, typer.Option("--title")] = None,
    author: Annotated[str, typer.Option("--author")] = "Pengembang Lokal",
) -> None:
    """Buat kerangka objek baru di workspace lokal."""
    if type_ not in TYPES:
        raise typer.BadParameter(f"harus salah satu dari {', '.join(TYPES)}", param_hint="--type")
    with open_db(ctx) as db:
        path = ws.new_object(db, slug, object_type=type_, workspace=workspace, title=title, author=author)  # type: ignore[arg-type]
    console.print(Text(f"Kerangka dibuat: {path}"))
    console.print("Lanjut: sunting kit-object.yaml, lalu jalankan 'radian-kit workspace sync'.")


def _summary(e: ws.CatalogEntry) -> dict[str, object]:
    return {
        "ref": e.ref,
        "namespace": e.namespace,
        "slug": e.slug,
        "version": e.version,
        "type": e.type,
        "title": e.title,
        "summary": e.summary,
        "category": e.category,
        "tags": list(e.tags),
        "stack": e.stack,
        "trust_level": e.trust_level,
        "trust_label": e.trust_label,
        "edit_label": e.edit_label,
    }
