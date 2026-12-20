"""Perintah ``kit ai``: kelola profil koneksi AI opsional (Ollama / OpenAI Kompatibel)."""

from __future__ import annotations

import json
from typing import Annotated

import typer
from rich.table import Table

from radian_kit.adapters import ai_settings as ais
from radian_kit.cli.common import console, err_console, open_db
from radian_kit.ui.ai_service import AIError, AIService

app = typer.Typer(help="Kelola profil koneksi AI opsional (Ollama lokal atau BYOK).", no_args_is_help=True)


def _fail(exc: Exception) -> typer.Exit:
    err_console.print(f"[red]Gagal:[/red] {exc}")
    return typer.Exit(1)


@app.command("list")
def list_cmd(ctx: typer.Context, as_json: Annotated[bool, typer.Option("--json")] = False) -> None:
    """Tampilkan profil AI dan yang aktif."""
    with open_db(ctx) as db:
        try:
            state = AIService().state(db)
        except ais.AISettingsError as exc:
            raise _fail(exc) from exc
    if as_json:
        console.print_json(json.dumps(state, ensure_ascii=False))
        return
    if not state["profiles"]:
        console.print("Belum ada profil AI (AI nonaktif). Tambahkan dengan: kit ai add ...")
        return
    t = Table()
    for c in ("Aktif", "Id", "Jenis", "Model", "Host", "Kunci"):
        t.add_column(c)
    for p in state["profiles"]:
        t.add_row("*" if p["id"] == state["active"] else "", p["id"], p["kind"], p["model"], p["host"], p["key_status"])
    console.print(t)


@app.command("add")
def add_cmd(
    ctx: typer.Context,
    pid: Annotated[str, typer.Argument(help="Id profil, mis. openai.")],
    kind: Annotated[str, typer.Option("--kind", "-k", help="ollama atau byok.")],
    model: Annotated[str, typer.Option("--model", "-m")],
    base_url: Annotated[str, typer.Option("--base-url", help="Wajib untuk byok (https).")] = "",
    key_env: Annotated[str, typer.Option("--key-env", help="Nama variabel lingkungan kunci (byok).")] = "",
    name: Annotated[str, typer.Option("--name", "-n")] = "",
) -> None:
    """Tambah/ubah profil. API Key diisi terpisah lewat `kit ai key <id>` (atau variabel lingkungan via --key-env)."""
    with open_db(ctx) as db:
        try:
            ais.save_profile(
                db,
                ais.Profile(id=pid, name=name or pid, kind=kind, model=model, base_url=base_url, api_key_env=key_env),
            )
        except ais.AISettingsError as exc:
            raise _fail(exc) from exc
    console.print(f"Profil '{pid}' disimpan.")


@app.command("use")
def use_cmd(
    ctx: typer.Context, pid: Annotated[str, typer.Argument(help="Id profil, atau 'off' untuk mematikan AI.")]
) -> None:
    """Pilih profil aktif ('off' = matikan AI)."""
    with open_db(ctx) as db:
        try:
            ais.set_active(db, None if pid == "off" else pid)
        except ais.AISettingsError as exc:
            raise _fail(exc) from exc
    console.print("AI dimatikan." if pid == "off" else f"Profil aktif: {pid}")


@app.command("remove")
def remove_cmd(ctx: typer.Context, pid: Annotated[str, typer.Argument()]) -> None:
    """Hapus profil."""
    with open_db(ctx) as db:
        try:
            ais.remove_profile(db, pid)
        except ais.AISettingsError as exc:
            raise _fail(exc) from exc
    console.print(f"Profil '{pid}' dihapus.")


@app.command("test")
def test_cmd(ctx: typer.Context, pid: Annotated[str, typer.Argument()]) -> None:
    """Uji koneksi: mengirim satu permintaan kecil tanpa data proyek."""
    with open_db(ctx) as db:
        try:
            res = AIService().test(db, pid)
        except (ais.AISettingsError, AIError) as exc:
            raise _fail(exc) from exc
    console.print(f"Terhubung ke {res['host']} ({res['ms']} ms): {res['reply']}")


@app.command("key")
def key_cmd(ctx: typer.Context, pid: Annotated[str, typer.Argument(help="Id profil OpenAI Kompatibel.")]) -> None:
    """Simpan API Key profil (diminta tersembunyi; tidak masuk riwayat shell)."""
    from radian_kit.adapters import ai_secrets

    key = typer.prompt("API Key", hide_input=True).strip()
    if not key:
        raise _fail(ValueError("API Key kosong."))
    with open_db(ctx) as db:
        try:
            ais.get_profile(db, pid)
            ai_secrets.save_key(db, pid, key)
        except (ais.AISettingsError, OSError) as exc:
            raise _fail(exc) from exc
    console.print(f"API Key profil '{pid}' tersimpan (terenkripsi bila Windows).")
