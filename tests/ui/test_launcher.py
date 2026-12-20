from __future__ import annotations

from typer.testing import CliRunner

from radian_kit.cli.main import app
from radian_kit.ui import launcher
from radian_kit.ui.page import render_page


def test_render_page_escapes_token_and_nonce():
    html = render_page('"><script>x</script>', "n&1")
    assert "<script>x</script>" not in html.split("</head>")[0] and "n&amp;1" in html


def test_ui_no_window_prints_local_url(monkeypatch, tmp_path):
    started = {}

    class Fake:
        port = 4321
        base_url = "http://127.0.0.1:4321"
        launch_url = "http://127.0.0.1:4321/?token=abc"

        def __init__(self, db, port=0, **kw):
            started["args"] = (db, port)
            started["kw"] = kw

        def serve_forever(self):
            started["served"] = True

        def shutdown(self):
            started["down"] = True

        def server_close(self):
            started["closed"] = True

    monkeypatch.setattr(launcher, "BoardServer", Fake)
    r = CliRunner().invoke(app, ["--db", str(tmp_path / "s.db"), "ui", "--no-window", "--port", "4321"])
    assert r.exit_code == 0, r.output
    assert "127.0.0.1:4321" in r.output and "token=abc" in r.output
    assert started["served"] and started["down"] and started["closed"] and started["args"][1] == 4321


def test_open_app_mode_and_webview_fallbacks(monkeypatch):
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None)
    assert launcher._open_app_mode("http://x") is False
    calls = []
    monkeypatch.setattr(launcher.shutil, "which", lambda name: "edge.exe" if name == "msedge" else None)
    monkeypatch.setattr(launcher.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    assert launcher._open_app_mode("http://x") is True and calls == [["edge.exe", "--app=http://x"]]
    import sys

    monkeypatch.setitem(sys.modules, "webview", None)  # simulasi pywebview tidak terpasang
    assert launcher._open_webview("http://x") is False


def test_render_page_reload_flag_only_when_requested():
    assert '<meta name="rk-reload"' not in render_page("t", "n")
    assert '<meta name="rk-reload"' in render_page("t", "n", reload=True)


def test_wait_forever_is_interruptible(monkeypatch):
    class Boom:
        def wait(self, timeout=None):
            assert timeout is not None  # polling pendek; tanpa batas waktu Ctrl+C tidak jalan di Windows
            raise KeyboardInterrupt

    monkeypatch.setattr(launcher.threading, "Event", Boom)
    import pytest

    with pytest.raises(KeyboardInterrupt):
        launcher._wait_forever()


def test_reload_child_uses_fixed_token_from_env(monkeypatch, tmp_path):
    seen = {}

    class Fake:
        base_url, launch_url = "http://127.0.0.1:1", "http://127.0.0.1:1/?token=x"

        def __init__(self, db, port=0, **kw):
            seen.update(kw)

        def serve_forever(self):
            pass

        def shutdown(self):
            pass

        def server_close(self):
            pass

    monkeypatch.setattr(launcher, "BoardServer", Fake)
    monkeypatch.setenv(launcher.TOKEN_ENV, "tok-tetap")
    r = CliRunner().invoke(app, ["--db", str(tmp_path / "s.db"), "ui", "--no-window", "--reload-child", "--port", "1"])
    assert r.exit_code == 0, r.output
    assert seen == {"token": "tok-tetap", "reload": True}
    seen.clear()
    monkeypatch.delenv(launcher.TOKEN_ENV)
    CliRunner().invoke(app, ["--db", str(tmp_path / "s.db"), "ui", "--no-window", "--port", "1"])
    assert seen == {"token": None, "reload": False}  # token env diabaikan di luar mode anak


def test_spawn_child_command_and_token_env(monkeypatch, tmp_path):
    got = {}
    monkeypatch.setattr(launcher.subprocess, "Popen", lambda cmd, env=None, **kw: got.update(cmd=cmd, env=env))
    launcher._spawn_child(tmp_path / "s.db", 5555, "rahasia")
    assert got["cmd"][1:3] == ["-m", "radian_kit.cli.main"] and "--reload-child" in got["cmd"]
    assert got["cmd"][got["cmd"].index("--port") + 1] == "5555" and "--db" in got["cmd"]
    assert got["env"][launcher.TOKEN_ENV] == "rahasia" and "rahasia" not in " ".join(got["cmd"])  # tidak di argv


def test_snapshot_detects_changed_python_files(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x", encoding="utf-8")
    (tmp_path / "b.txt").write_text("x", encoding="utf-8")
    before = launcher._snapshot(tmp_path)
    assert list(before) == [str(f)]
    import os

    os.utime(f, (before[str(f)] + 5, before[str(f)] + 5))
    assert launcher._snapshot(tmp_path)[str(f)] != before[str(f)]
