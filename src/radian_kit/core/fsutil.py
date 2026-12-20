"""Utilitas berkas lintas-platform."""

from __future__ import annotations

import os
import time
from pathlib import Path

_ATTEMPTS = 8
_DELAY = 0.05


def replace_file(src: Path | str, dst: Path | str) -> None:
    """``os.replace`` dengan percobaan ulang singkat.

    Di Windows, penimpaan berkas yang baru saja ditulis/dibaca dapat gagal sesaat dengan ``PermissionError``
    (WinError 5/32) karena antivirus atau pengindeks memegang berkas itu. Galat nyata (izin ditolak terus-menerus)
    tetap dilempar setelah percobaan terakhir.
    """
    for attempt in range(_ATTEMPTS):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == _ATTEMPTS - 1:
                raise
            time.sleep(_DELAY * (attempt + 1))
