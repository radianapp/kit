"""Titik masuk CLI ``radian-kit``."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from radian_kit import __version__
from radian_kit.cli import ai, catalog, design, preset, project, workspace
from radian_kit.mcp.cli import agents_app, mcp
from radian_kit.ui.launcher import ui

app = typer.Typer(help="radian-kit — komposer proyek & siklus hidup komponen lokal-first.", no_args_is_help=True)
app.add_typer(workspace.app, name="workspace")
app.add_typer(catalog.app, name="catalog")
app.add_typer(design.app, name="design")
app.add_typer(preset.app, name="preset")
app.add_typer(ai.app, name="ai")
app.command("new-object")(catalog.new_object)
app.command("ui")(ui)
app.command("mcp")(mcp)
app.add_typer(agents_app, name="agents")
for _name in ("init", "add", "remove", "upgrade", "eject", "pin", "unpin", "rollback", "validate", "verify", "detach"):
    app.command(_name)(getattr(project, _name))
app.add_typer(project.projects_app, name="projects")
app.add_typer(project.audit_app, name="audit")


def _version(value: bool) -> None:
    if value:
        typer.echo(f"radian-kit {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    db: Annotated[
        Path | None,
        typer.Option("--db", envvar="RADIAN_KIT_DB", help="Path state.db (default ~/.radian-kit/state.db)."),
    ] = None,
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Tampilkan versi.")
    ] = False,
) -> None:
    ctx.obj = {"db": db}


if __name__ == "__main__":
    app()
