"""Perintah ``radian-kit workspace add/list/sync/remove``."""

from __future__ import annotations

from typing import Annotated

import typer
from rich.table import Table
from rich.text import Text

from radian_kit.cli.common import console, err_console, open_db
from radian_kit.core import bundled
from radian_kit.core import workspaces as ws
from radian_kit.core.workspaces import TRUST_LABELS

app = typer.Typer(help="Kelola workspace objek (@local, @official, @community).", no_args_is_help=True)


@app.command("add")
def add(
    ctx: typer.Context,
    source: Annotated[str, typer.Argument(help="Folder lokal atau URL repositori Git.")],
    namespace: Annotated[
        str | None, typer.Option("--namespace", "-n", help="Namespace (default: local / nama repo).")
    ] = None,
    trust: Annotated[str | None, typer.Option("--trust", help="local | official | community.")] = None,
    name: Annotated[str | None, typer.Option("--name", help="Nama tampilan.")] = None,
    git: Annotated[bool, typer.Option("--git", help="Paksa perlakukan sumber sebagai repositori Git.")] = False,
    sync: Annotated[bool, typer.Option("--sync/--no-sync", help="Langsung sinkronkan setelah ditambahkan.")] = True,
) -> None:
    """Daftarkan workspace baru dan (default) langsung mengindeks objeknya."""
    with open_db(ctx) as db:
        row = ws.add_workspace(
            db,
            source,
            namespace=namespace,
            trust_level=trust,
            display_name=name,
            source_type="git" if git else None,
        )
        console.print(Text(f"Workspace @{row['namespace']} ({TRUST_LABELS[row['trust_level']]}) ditambahkan."))
        if sync:
            _print_report(ws.sync_workspace(db, row["namespace"]))


@app.command("list")
def list_(ctx: typer.Context) -> None:
    """Tampilkan semua workspace terdaftar."""
    with open_db(ctx) as db:
        rows = db.list_workspaces()
        if not rows:
            console.print("Belum ada workspace. Jalankan: radian-kit workspace add <folder>")
            return
        counts = {
            r["workspace_id"]: r["n"]
            for r in db.conn.execute("SELECT workspace_id, COUNT(*) AS n FROM kit_objects GROUP BY workspace_id")
        }
        table = Table("Namespace", "Label", "Tipe", "Objek", "Sumber", "Sinkron Terakhir")
        for r in rows:
            table.add_row(
                Text(f"@{r['namespace']}"),
                Text(TRUST_LABELS[r["trust_level"]]),
                Text(r["source_type"]),
                Text(str(counts.get(r["id"], 0))),
                Text(r["source_uri"]),
                Text(r["last_synced_at"] or "-"),
            )
        console.print(table)


@app.command("sync")
def sync(
    ctx: typer.Context,
    namespace: Annotated[str | None, typer.Argument(help="Namespace; kosong = semua workspace.")] = None,
) -> None:
    """Sinkronkan indeks katalog dari workspace."""
    with open_db(ctx) as db:
        targets = [namespace.lstrip("@")] if namespace else [r["namespace"] for r in db.list_workspaces()]
        if not targets:
            console.print("Belum ada workspace untuk disinkronkan.")
            return
        failed = False
        for ns in targets:
            try:
                report = ws.sync_workspace(db, ns)
            except ws.WorkspaceError as exc:
                if namespace:
                    raise
                err_console.print(Text(f"@{ns}: {exc}", style="red"))
                failed = True
                continue
            _print_report(report)
        if failed:
            raise typer.Exit(1)


@app.command("remove")
def remove(ctx: typer.Context, namespace: Annotated[str, typer.Argument()]) -> None:
    """Hapus workspace dari daftar (folder di disk tidak dihapus)."""
    with open_db(ctx) as db:
        ws.remove_workspace(db, namespace.lstrip("@"))
        console.print(Text(f"Workspace @{namespace.lstrip('@')} dihapus dari daftar."))


@app.command("restore-official")
def restore_official(ctx: typer.Context) -> None:
    """Daftarkan ulang @official dari katalog bawaan paket (setelah pernah dihapus)."""
    with open_db(ctx) as db:
        if db.get_workspace("official") is not None:
            console.print(Text("@official sudah terdaftar."))
            return
        if bundled.ensure_official_workspace(db, force=True) is None:
            err_console.print(Text("Gagal: katalog @official bawaan tidak ditemukan di instalasi ini.", style="red"))
            raise typer.Exit(1)
        console.print(Text("@official didaftarkan dari katalog bawaan paket."))


def _print_report(r: ws.SyncReport) -> None:
    console.print(
        Text(
            f"@{r.namespace}: {r.indexed} objek terindeks "
            f"(baru {r.added}, diperbarui {r.updated}, tetap {r.unchanged}, dihapus {r.removed})."
        )
    )
    for path, msg in r.errors:
        err_console.print(Text(f"  dilewati {path}: {msg}", style="yellow"))
