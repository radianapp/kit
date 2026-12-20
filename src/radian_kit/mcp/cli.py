"""Perintah ``radian-kit mcp`` (server stdio) dan ``radian-kit agents sync``."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from radian_kit.cli.common import console, db_path_from, err_console
from radian_kit.core import agents_sync as ag
from radian_kit.mcp.server import McpServer

agents_app = typer.Typer(help="Sinkronkan AGENTS.md proyek target.", no_args_is_help=True)


def mcp(ctx: typer.Context) -> None:
    """Jalankan MCP Server lokal via stdio (6 tool; tanpa akses shell bebas)."""
    with contextlib.suppress(KeyboardInterrupt):
        McpServer(db_path_from(ctx)).serve()


@agents_app.command("sync")
def agents_sync(
    project: Annotated[Path, typer.Option("--project", "-p", help="Folder proyek (default: folder saat ini).")] = Path(
        "."
    ),
    force: Annotated[bool, typer.Option("--force", help="Tulis meski ai.sync_agents_md=false di kit.yaml.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Hanya laporkan; tidak menulis.")] = False,
) -> None:
    """Tulis/perbarui blok radian-kit di AGENTS.md (aturan kerja + jejak DESIGN.md)."""
    try:
        result = ag.sync_agents_md(project, force=force, dry_run=dry_run)
    except ag.AgentsSyncError as exc:
        err_console.print(Text(f"Gagal: {exc}", style="red"))
        raise typer.Exit(1) from exc
    labels = {
        "created": "dibuat",
        "updated": "diperbarui",
        "unchanged": "sudah mutakhir",
        "disabled": "dilewati (ai.sync_agents_md=false; pakai --force)",
    }
    console.print(Text(f"{ag.AGENTS_FILE} {labels[result.action]}."))
