"""Utilitas bersama CLI: koneksi state.db dan penanganan galat ramah pengguna."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import typer
from rich.console import Console

from radian_kit.core.bundled import ensure_official_workspace
from radian_kit.core.db import DatabaseError, StateDB
from radian_kit.core.workspaces import CatalogError, WorkspaceError

console = Console()
err_console = Console(stderr=True)


def db_path_from(ctx: typer.Context) -> Path | None:
    return ctx.obj.get("db") if ctx.obj else None


@contextmanager
def open_db(ctx: typer.Context) -> Iterator[StateDB]:
    """Buka ``state.db``; galat domain dicetak singkat dan keluar dengan kode 1."""
    try:
        with StateDB(db_path_from(ctx)) as db:
            ensure_official_workspace(db)  # katalog @official bawaan paket; tidak menimpa pilihan pengguna
            yield db
    except (WorkspaceError, CatalogError, DatabaseError) as exc:
        err_console.print(f"[red]Gagal:[/red] {_plain(str(exc))}")
        raise typer.Exit(1) from exc


def _plain(text: str) -> str:
    from rich.markup import escape

    return escape(text)
