"""Perintah ``radian-kit ui``: jalankan server lokal lalu buka jendela desktop (pywebview) atau peramban app-mode.

Mode ``--reload`` (pengembangan): server berjalan di proses anak yang dimulai ulang otomatis saat berkas ``.py``
radian-kit berubah, dan halaman di peramban memuat ulang sendiri. Token sesi dan port dipertahankan antar-restart.
"""

from __future__ import annotations

import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

import radian_kit
from radian_kit.cli.common import console, db_path_from, err_console
from radian_kit.ui.server import BoardServer

TOKEN_ENV = "RADIAN_KIT_UI_TOKEN"  # hanya dibaca oleh proses anak --reload-child


def _open_webview(url: str) -> bool:
    try:
        import webview  # type: ignore[import-not-found]  # opsional: uv add pywebview
    except ImportError:
        return False
    webview.create_window("radian-kit", url, width=1280, height=820)
    webview.start()
    return True


def _open_app_mode(url: str) -> bool:
    """Chrome/Edge ``--app`` (jendela tanpa bilah alamat); False bila tidak ada."""
    for name in ("msedge", "chrome", "google-chrome", "chromium", "microsoft-edge"):
        exe = shutil.which(name)
        if exe:
            subprocess.Popen([exe, f"--app={url}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    return False


def _open_window(url: str) -> bool:
    """Buka jendela; True bila pywebview (memblokir sampai jendela ditutup)."""
    if _open_webview(url):
        return True
    if not _open_app_mode(url) and not webbrowser.open(url):
        err_console.print(Text(f"Tidak bisa membuka jendela otomatis. Buka manual: {url}", style="yellow"))
    return False


def _wait_forever() -> None:
    # Event().wait() tanpa batas waktu tidak bisa diputus Ctrl+C di Windows; polling pendek mengatasinya.
    stop = threading.Event()
    while not stop.wait(0.5):
        pass


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _snapshot(root: Path) -> dict[str, float]:
    out: dict[str, float] = {}
    for p in root.rglob("*.py"):
        try:
            out[str(p)] = p.stat().st_mtime
        except OSError:
            continue
    return out


def _spawn_child(db: Path | None, port: int, token: str) -> subprocess.Popen[bytes]:
    cmd = [sys.executable, "-m", "radian_kit.cli.main"]
    if db is not None:
        cmd += ["--db", str(db)]
    cmd += ["ui", "--no-window", "--port", str(port), "--reload-child"]
    return subprocess.Popen(cmd, env={**os.environ, TOKEN_ENV: token})


def _stop(child: subprocess.Popen[bytes] | None) -> None:
    if child is None or child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


def _wait_port(port: int, timeout: float = 15.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def _watch(
    db: Path | None, port: int, token: str, state: dict[str, subprocess.Popen[bytes] | None], stop: threading.Event
) -> None:
    root = Path(radian_kit.__file__).resolve().parent
    seen = _snapshot(root)
    while not stop.wait(0.7):
        now = _snapshot(root)
        changed = sorted(p for p in now if seen.get(p) != now[p]) or sorted(set(seen) - set(now))
        if not changed:
            continue
        time.sleep(0.3)  # tunggu penyimpanan beruntun selesai
        seen = _snapshot(root)
        console.print(Text(f"Perubahan terdeteksi: {Path(changed[0]).name} — memuat ulang server…", style="cyan"))
        _stop(state["child"])
        state["child"] = _spawn_child(db, port, token)


def _run_reload(db: Path | None, port: int, no_window: bool) -> None:
    port = port or _free_port()
    token = secrets.token_urlsafe(32)
    state: dict[str, subprocess.Popen[bytes] | None] = {"child": _spawn_child(db, port, token)}
    stop = threading.Event()
    console.print(Text(f"Mode auto-reload: memantau perubahan .py di {Path(radian_kit.__file__).parent}"))
    if not _wait_port(port):
        _stop(state["child"])
        raise typer.Exit(1)
    url = f"http://127.0.0.1:{port}/?token={token}"
    threading.Thread(target=_watch, args=(db, port, token, state, stop), daemon=True, name="radian-kit-reload").start()
    try:
        if no_window:
            console.print(Text(f"Buka: {url}"))
            _wait_forever()
        elif not _open_window(url):
            _wait_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        _stop(state["child"])


def ui(
    ctx: typer.Context,
    port: Annotated[int, typer.Option("--port", min=0, max=65535, help="Port (0 = acak).")] = 0,
    no_window: Annotated[bool, typer.Option("--no-window", help="Hanya cetak URL; jangan buka jendela.")] = False,
    reload: Annotated[
        bool,
        typer.Option("--reload", help="Pengembangan: mulai ulang server dan muat ulang halaman saat kode berubah."),
    ] = False,
    reload_child: Annotated[bool, typer.Option("--reload-child", hidden=True)] = False,
) -> None:
    """Buka Visual Board (jendela desktop lokal di 127.0.0.1)."""
    db: Path | None = db_path_from(ctx)
    if reload and not reload_child:
        return _run_reload(db, port, no_window)
    token = os.environ.get(TOKEN_ENV) if reload_child else None
    server = BoardServer(db, port=port, token=token, reload=reload_child)
    url = server.launch_url
    console.print(Text(f"Visual Board berjalan di {server.base_url} (hanya lokal). Tekan Ctrl+C untuk berhenti."))
    try:
        if no_window or reload_child:
            if not reload_child:
                console.print(Text(f"Buka: {url}"))
            server.serve_forever()
            return
        server.start_background()
        if _open_webview(url):
            return
        if not _open_app_mode(url) and not webbrowser.open(url):
            err_console.print(Text(f"Tidak bisa membuka jendela otomatis. Buka manual: {url}", style="yellow"))
        _wait_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
