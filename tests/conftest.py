"""Konfigurasi pytest tingkat repo."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_bundled_catalog(monkeypatch):
    """Tes tidak boleh mendaftarkan @official bawaan secara otomatis (tes memakai katalog buatan sendiri).

    Tes yang memang menguji pendaftaran otomatis menghapus variabel ini (``monkeypatch.delenv``).
    """
    monkeypatch.setenv("RADIAN_KIT_BUNDLED_CATALOG", "off")
