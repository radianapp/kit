"""Penyimpanan kunci API lokal untuk profil AI (opsional, di samping ``ai.json``).

Windows: dienkripsi dengan DPAPI (``CryptProtectData``) sehingga hanya akun Windows yang sama yang
dapat membukanya. OS lain: berkas ``ai-keys.json`` dengan izin 0600 (tanpa enkripsi; dinyatakan jelas).
Kunci tidak pernah ditampilkan, dicatat, atau dikirim kembali ke antarmuka.
"""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from radian_kit.core.fsutil import replace_file

if TYPE_CHECKING:
    from radian_kit.core.db import StateDB

FILE_NAME = "ai-keys.json"


def _file(db: StateDB) -> Path:
    return db.path.with_name(FILE_NAME)


def _blob(data: bytes) -> tuple[object, object]:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    return Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _dpapi(data: bytes, *, protect: bool) -> bytes:
    import ctypes

    blob_in, _keep = _blob(data)
    blob_out = type(blob_in)()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData  # type: ignore[attr-defined]
    ok = fn(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out))  # type: ignore[arg-type]
    if not ok:
        raise OSError("DPAPI gagal memproses kunci.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)  # type: ignore[attr-defined]
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)  # type: ignore[attr-defined]


def _read(db: StateDB) -> dict[str, dict[str, str]]:
    f = _file(db)
    if not f.exists():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(db: StateDB, data: dict[str, dict[str, str]]) -> None:
    f = _file(db)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    if sys.platform != "win32":
        os.chmod(tmp, 0o600)
    replace_file(tmp, f)


def has_key(db: StateDB, pid: str) -> bool:
    return pid in _read(db)


def save_key(db: StateDB, pid: str, key: str) -> None:
    raw = key.encode("utf-8")
    if sys.platform == "win32":
        entry = {"scheme": "dpapi", "data": base64.b64encode(_dpapi(raw, protect=True)).decode()}
    else:
        entry = {"scheme": "plain", "data": base64.b64encode(raw).decode()}
    data = _read(db)
    data[pid] = entry
    _write(db, data)


def load_key(db: StateDB, pid: str) -> str:
    entry = _read(db).get(pid)
    if not entry:
        return ""
    try:
        raw = base64.b64decode(entry["data"])
        if entry.get("scheme") == "dpapi":
            raw = _dpapi(raw, protect=False)
        return raw.decode("utf-8")
    except (OSError, ValueError, KeyError):
        return ""


def delete_key(db: StateDB, pid: str) -> None:
    data = _read(db)
    if data.pop(pid, None) is not None:
        _write(db, data)
