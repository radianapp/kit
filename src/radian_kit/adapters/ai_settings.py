"""Profil koneksi AI opsional (Ollama lokal atau BYOK) yang disimpan di ``ai.json`` di samping ``state.db``.

Berkas ini tidak pernah memuat API Key. Kunci disimpan terpisah dan terenkripsi oleh ``ai_secrets``;
``api_key_env`` opsional (memakai variabel lingkungan yang sudah ada).
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from radian_kit.adapters.llm import DEFAULT_OLLAMA_URL, LLMConfig, LLMError, _check_url
from radian_kit.core.fsutil import replace_file

if TYPE_CHECKING:
    from radian_kit.core.db import StateDB

FILE_NAME = "ai.json"
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
KINDS = ("ollama", "byok")
DEFAULT_KEY_ENV = "RADIAN_KIT_AI_KEY"  # nama internal bila pengguna hanya menempelkan API Key


class AISettingsError(Exception):
    """Galat pengaturan AI yang aman ditampilkan ke pengguna."""


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    kind: str  # ollama | byok
    model: str
    base_url: str = ""
    api_key_env: str = ""

    def to_config(self, timeout: float = 60.0) -> LLMConfig:
        return LLMConfig(
            provider=self.kind,
            model=self.model,
            base_url=self.base_url,
            api_key_env=self.api_key_env or DEFAULT_KEY_ENV,
            timeout=timeout,
        )

    @property
    def host(self) -> str:
        from urllib.parse import urlsplit

        url = self.base_url or (DEFAULT_OLLAMA_URL if self.kind == "ollama" else "")
        return urlsplit(url).hostname or ""

    @property
    def is_local(self) -> bool:
        return self.kind == "ollama"


def settings_file(db: StateDB) -> Path:
    return db.path.with_name(FILE_NAME)


def validate(p: Profile) -> Profile:
    if not ID_RE.match(p.id):
        raise AISettingsError("Id profil: huruf kecil, angka, dan tanda hubung.")
    if not p.name.strip():
        raise AISettingsError("Nama profil wajib diisi.")
    if p.kind not in KINDS:
        raise AISettingsError("Jenis harus ollama atau byok.")
    if not p.model.strip():
        raise AISettingsError("Nama model wajib diisi.")
    try:
        if p.kind == "ollama":
            _check_url(p.base_url or DEFAULT_OLLAMA_URL, require_loopback=True)
        else:
            if not p.base_url:
                raise AISettingsError("Base URL wajib diisi untuk BYOK (mis. https://api.openai.com/v1).")
            _check_url(p.base_url, require_loopback=False)
            if p.api_key_env and not ENV_RE.match(p.api_key_env):
                raise AISettingsError("Nama variabel lingkungan kunci tidak valid (mis. OPENAI_API_KEY).")
    except LLMError as exc:
        raise AISettingsError(str(exc)) from exc
    return p


def _read(db: StateDB) -> dict[str, Any]:
    f = settings_file(db)
    if not f.exists():
        return {"active": None, "profiles": []}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        profiles = [
            Profile(**{k: v for k, v in raw.items() if k in Profile.__dataclass_fields__}) for raw in data["profiles"]
        ]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise AISettingsError(f"{f.name} rusak; perbaiki atau hapus berkas itu ({exc.__class__.__name__}).") from exc
    return {"active": data.get("active"), "profiles": profiles}


def _write(db: StateDB, active: str | None, profiles: list[Profile]) -> None:
    f = settings_file(db)
    f.parent.mkdir(parents=True, exist_ok=True)
    payload = {"active": active, "profiles": [asdict(p) for p in profiles]}
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    replace_file(tmp, f)


def list_profiles(db: StateDB) -> tuple[list[Profile], str | None]:
    data = _read(db)
    ids = {p.id for p in data["profiles"]}
    active = data["active"] if data["active"] in ids else None
    return data["profiles"], active


def get_profile(db: StateDB, pid: str) -> Profile:
    for p in list_profiles(db)[0]:
        if p.id == pid:
            return p
    raise AISettingsError(f"Profil AI '{pid}' tidak ditemukan.")


def active_profile(db: StateDB) -> Profile | None:
    profiles, active = list_profiles(db)
    return next((p for p in profiles if p.id == active), None)


def save_profile(db: StateDB, p: Profile) -> Profile:
    validate(p)
    profiles, active = list_profiles(db)
    profiles = [x for x in profiles if x.id != p.id] + [p]
    profiles.sort(key=lambda x: x.id)
    _write(db, active or p.id, profiles)  # profil pertama otomatis aktif
    return p


def remove_profile(db: StateDB, pid: str) -> None:
    profiles, active = list_profiles(db)
    if all(p.id != pid for p in profiles):
        raise AISettingsError(f"Profil AI '{pid}' tidak ditemukan.")
    _write(db, None if active == pid else active, [p for p in profiles if p.id != pid])


def set_active(db: StateDB, pid: str | None) -> None:
    """``None`` = matikan AI."""
    profiles, _ = list_profiles(db)
    if pid is not None and all(p.id != pid for p in profiles):
        raise AISettingsError(f"Profil AI '{pid}' tidak ditemukan.")
    _write(db, pid, profiles)
