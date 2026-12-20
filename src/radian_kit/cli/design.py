"""Perintah ``radian-kit design search|pull|sync|export`` untuk ``DESIGN.md`` proyek target."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.table import Table
from rich.text import Text

from radian_kit.cli.common import console, err_console, open_db
from radian_kit.core import design_md as dm
from radian_kit.core import workspaces as ws

app = typer.Typer(help="Kelola DESIGN.md & design tokens untuk AI coding agent.", no_args_is_help=True)

ProjectOpt = Annotated[Path, typer.Option("--project", "-p", help="Folder proyek (default: folder saat ini).")]
AdoptOpt = Annotated[
    bool, typer.Option("--adopt", help="Tambahkan blok radian-kit ke DESIGN.md yang ada (isi lama tetap).")
]
ForceOpt = Annotated[bool, typer.Option("--force", help="Timpa blok radian-kit meski diubah manual.")]
DryRunOpt = Annotated[bool, typer.Option("--dry-run", help="Hanya tampilkan hasil; tidak menulis apa pun.")]
JsonOpt = Annotated[bool, typer.Option("--json", help="Keluaran JSON.")]


def _fail(message: str) -> typer.Exit:
    err_console.print(Text(f"Gagal: {message}", style="red"))
    return typer.Exit(1)


def _report(result: dm.SyncResult, as_json: bool, dry_run: bool) -> None:
    if as_json:
        console.print_json(
            json.dumps(
                {
                    "path": str(result.path),
                    "action": result.action,
                    "dry_run": dry_run,
                    "sources": result.sources,
                    "conflicts": result.conflicts,
                    "block_sha256": result.sha256,
                }
            )
        )
        return
    labels = {"created": "dibuat", "updated": "diperbarui", "unchanged": "sudah mutakhir"}
    prefix = "Pratinjau: " if dry_run else ""
    console.print(Text(f"{prefix}{dm.DESIGN_FILE} {labels[result.action]} ({len(result.sources)} sumber)."))
    for src in result.sources:
        console.print(Text(f"  - {src}", style="dim"))
    for c in result.conflicts:
        console.print(Text(f"Konflik token: {c}", style="yellow"))


@app.command("search")
def search(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Kata kunci (slug, judul, ringkasan, kategori, tag).")] = "",
    workspace: Annotated[str | None, typer.Option("--workspace", "-w", help="Batasi ke satu namespace.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Cari objek katalog yang menyumbang design tokens / DESIGN.md."""
    with open_db(ctx) as db:
        found = [e for e in ws.search_objects(db, query, workspace=workspace) if dm.has_design(e)]
    if as_json:
        console.print_json(
            json.dumps([{"ref": e.ref, "title": e.title, "trust": e.trust_level, "summary": e.summary} for e in found])
        )
        return
    if not found:
        console.print("Tidak ada objek dengan design_md yang cocok.")
        return
    table = Table("Ref", "Label", "Judul", "Ringkasan")
    for e in found:
        table.add_row(Text(e.ref), Text(e.trust_label), Text(e.title), Text(e.summary))
    console.print(table)


@app.command("pull")
def pull(
    ctx: typer.Context,
    refs: Annotated[list[str], typer.Argument(help="@namespace/slug[@versi] yang design-nya ditarik.")],
    project: ProjectOpt = Path("."),
    adopt: AdoptOpt = False,
    force: ForceOpt = False,
    dry_run: DryRunOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Tarik design tokens objek katalog ke DESIGN.md proyek (tanpa memasang objeknya)."""
    with open_db(ctx) as db:
        try:
            result = dm.sync_project(
                db,
                project,
                extra_refs=refs,
                adopt=adopt,
                force=force,
                dry_run=dry_run,
                action_label="pull",
            )
        except dm.DesignMdError as exc:
            raise _fail(str(exc)) from exc
    _report(result, as_json, dry_run)


@app.command("sync")
def sync(
    ctx: typer.Context,
    project: ProjectOpt = Path("."),
    adopt: AdoptOpt = False,
    force: ForceOpt = False,
    dry_run: DryRunOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Bangun ulang blok DESIGN.md dari objek UI terpasang (dan hasil 'design pull')."""
    with open_db(ctx) as db:
        try:
            result = dm.sync_project(db, project, adopt=adopt, force=force, dry_run=dry_run)
        except dm.DesignMdError as exc:
            raise _fail(str(exc)) from exc
    _report(result, as_json, dry_run)


@app.command("export")
def export(
    ctx: typer.Context,
    project: ProjectOpt = Path("."),
    ref: Annotated[
        list[str] | None,
        typer.Option("--ref", "-r", help="Ekspor dari ref katalog ini saja (tanpa proyek); boleh berulang."),
    ] = None,
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Tulis ke berkas (default: stdout).")] = None,
    name: Annotated[str, typer.Option("--name", help="Judul dokumen saat memakai --ref.")] = "Proyek",
) -> None:
    """Ekspor DESIGN.md gabungan (stdout atau berkas) tanpa mengubah proyek."""
    with open_db(ctx) as db:
        try:
            if ref:
                result = dm.merge_fragments(name, dm.resolve_refs(db, ref))
            else:
                result, _ = dm.build_for_project(db, project)
            document = result.block + "\n"
            problems = dm.validate_design_md(document)
            if problems:
                raise dm.DesignMdError("DESIGN.md hasil tidak valid: " + problems[0])
        except dm.DesignMdError as exc:
            raise _fail(str(exc)) from exc
    for c in result.conflicts:
        err_console.print(Text(f"Konflik token: {c}", style="yellow"))
    if output is None:
        typer.echo(document, nl=False)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(document.encode("utf-8"))
    console.print(Text(f"Ditulis ke {output} ({len(result.sources)} sumber)."))
