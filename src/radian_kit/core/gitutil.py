"""Pembantu Git tipis untuk rollback sadar-Git: titik kembali dicatat saat operasi, dipakai saat ``rollback``.

Hanya membaca/menulis lewat perintah ``git`` bawaan di folder proyek (bisa subfolder repo, mis. ``backend/``).
Tanpa Git atau di luar repo, semua fungsi mengembalikan ``None`` dan rollback ditolak dengan alasan jelas.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GitState:
    head: str  # SHA HEAD saat operasi
    clean: bool  # folder proyek bersih (tanpa perubahan/berkas baru yang belum di-commit) sebelum operasi


def _git(root: Path, *args: str) -> tuple[int, bytes]:
    try:
        proc = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return 127, b""
    return proc.returncode, proc.stdout


def git_state(root: Path) -> GitState | None:
    """Keadaan Git folder ``root``; None bila bukan repo, tanpa commit, atau git tidak tersedia."""
    code, out = _git(root, "rev-parse", "--verify", "HEAD")
    if code != 0:
        return None
    head = out.decode().strip()
    code, status = _git(root, "status", "--porcelain", "--", ".")
    if code != 0:
        return None
    return GitState(head, clean=not status.strip())


def is_ancestor(root: Path, commit: str) -> bool:
    """``commit`` masih ada di riwayat HEAD saat ini."""
    code, _ = _git(root, "merge-base", "--is-ancestor", commit, "HEAD")
    return code == 0


def show_file(root: Path, commit: str, rel: str) -> bytes | None:
    """Isi berkas ``rel`` (relatif ke ``root``) pada ``commit``; None bila belum ada di commit itu."""
    code, out = _git(root, "show", f"{commit}:./{rel}")
    return out if code == 0 else None
