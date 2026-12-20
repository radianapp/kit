from __future__ import annotations

import os

import pytest

from radian_kit.core import fsutil


def test_replace_file_replaces_existing_target(tmp_path):
    src, dst = tmp_path / "a.tmp", tmp_path / "a"
    dst.write_text("lama", encoding="utf-8")
    src.write_text("baru", encoding="utf-8")
    fsutil.replace_file(src, dst)
    assert dst.read_text(encoding="utf-8") == "baru" and not src.exists()


def test_replace_file_retries_transient_permission_error(tmp_path, monkeypatch):
    calls = []
    real = os.replace

    def flaky(src, dst):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("[WinError 5] Access is denied")
        real(src, dst)

    monkeypatch.setattr(fsutil.os, "replace", flaky)
    monkeypatch.setattr(fsutil.time, "sleep", lambda s: None)
    src, dst = tmp_path / "a.tmp", tmp_path / "a"
    src.write_text("x", encoding="utf-8")
    fsutil.replace_file(src, dst)
    assert len(calls) == 3 and dst.read_text(encoding="utf-8") == "x"


def test_replace_file_raises_after_persistent_permission_error(tmp_path, monkeypatch):
    calls = []

    def denied(src, dst):
        calls.append(1)
        raise PermissionError("selalu ditolak")

    monkeypatch.setattr(fsutil.os, "replace", denied)
    monkeypatch.setattr(fsutil.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        fsutil.replace_file(tmp_path / "a.tmp", tmp_path / "a")
    assert len(calls) == fsutil._ATTEMPTS
