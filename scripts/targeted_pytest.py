"""Jalankan pytest hanya pada berkas uji milik repo ini (dipakai `rakit verify` terarah).

`rakit verify` mengoper semua berkas uji yang berubah, termasuk tes templat (`*.py.jinja` di
katalog) yang bukan tes repo ini; pytest menolaknya dengan kode keluar 4. Skrip ini membuang
berkas non-`.py` dan yang di luar `tests/`, lalu meneruskan sisanya ke pytest. Berkas `conftest.py`/pembantu
di subfolder `tests/` diganti seluruh subfolder-nya (pytest salah memuat conftest sebagai berkas uji); yang di akar
`tests/` dilewati karena dampaknya seluruh suite (dijalankan di G3/CI). Bila tidak ada
yang tersisa, tes terarah dianggap lulus (tidak ada tes repo yang terdampak).

Batas server: perintah yang dicatat `rakit verify` maksimal sekitar 500 karakter (diukur di
W-026; 400 lolos, 500 ditolak HTTP 422). Pada cabang bertumpuk daftar berkas bisa panjang, jadi
jalankan `rakit verify --base <cabang-induk>` agar hanya berkas milik tiket yang dioper.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import PurePath


def pilih(args: list[str]) -> tuple[list[str], list[str]]:
    """Pisahkan argumen menjadi (berkas uji repo yang valid, opsi pytest)."""
    opsi = [a for a in args if a.startswith("-")]
    berkas = [a for a in args if not a.startswith("-")]
    uji: list[str] = []
    for b in berkas:
        parts = PurePath(b.replace("\\", "/")).parts
        if not b.endswith(".py") or parts[:1] != ("tests",):
            continue
        if parts[-1].startswith("test_"):
            target = b
        elif len(parts) > 2:  # conftest/helper di subfolder: jalankan seluruh subfolder itu
            target = "/".join(parts[:-1])
        else:  # conftest/helper di akar tests/: dampaknya seluruh suite, ditunda ke G3/CI
            continue
        if target not in uji and not any(target.startswith(u + "/") for u in uji):
            uji.append(target)
    return [u for u in uji if not any(u != v and u.startswith(v + "/") for v in uji)], opsi


def main(argv: list[str]) -> int:
    uji, opsi = pilih(argv)
    if not uji:
        print("targeted_pytest: tidak ada berkas uji repo yang berubah; dilewati.")
        return 0
    return subprocess.call([sys.executable, "-m", "pytest", *uji, *opsi])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
