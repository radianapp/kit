"""Konektor LLM opsional: Ollama lokal, BYOK (API kompatibel OpenAI), atau nonaktif.

Operasi inti radian-kit (init/add/verify/MCP) deterministik dan TIDAK PERNAH memanggil modul ini.
Kunci API tidak disimpan di konfigurasi: konfigurasi hanya menyebut *nama* variabel lingkungan.
"""

from __future__ import annotations

import ipaddress
import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlsplit

PROVIDERS = ("off", "ollama", "byok")
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_TIMEOUT = 60.0
MAX_RESPONSE = 4 * 1024 * 1024

Transport = Callable[[str, dict[str, str], bytes | None, float], bytes]


class LLMError(Exception):
    """Konfigurasi atau pemanggilan LLM gagal."""


class LLMDisabled(LLMError):
    """AI dinonaktifkan (provider ``off``)."""


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "off"
    model: str = ""
    base_url: str = ""
    api_key_env: str = ""
    timeout: float = DEFAULT_TIMEOUT


class LLMClient(Protocol):
    def complete(self, prompt: str, *, system: str | None = None) -> str: ...


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check_url(url: str, *, require_loopback: bool, allow_http_loopback: bool = True) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise LLMError(f"base_url tidak valid: {url!r}")
    if parts.username or parts.password:
        raise LLMError("base_url tidak boleh memuat kredensial.")
    loop = _is_loopback(parts.hostname)
    if require_loopback and not loop:
        raise LLMError("Ollama lokal hanya boleh di alamat loopback (127.0.0.1/localhost).")
    if parts.scheme == "http" and not (loop and allow_http_loopback):
        raise LLMError("BYOK wajib memakai https (kecuali alamat loopback).")
    return url.rstrip("/")


def load_config(env: Mapping[str, str] | None = None) -> LLMConfig:
    """Baca konfigurasi dari ``RADIAN_KIT_LLM_*`` (provider, model, base_url, api_key_env, timeout)."""
    e = os.environ if env is None else env
    provider = e.get("RADIAN_KIT_LLM_PROVIDER", "off").strip().lower() or "off"
    if provider not in PROVIDERS:
        raise LLMError(f"RADIAN_KIT_LLM_PROVIDER harus salah satu dari {', '.join(PROVIDERS)}: {provider!r}")
    try:
        timeout = float(e.get("RADIAN_KIT_LLM_TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError as exc:
        raise LLMError("RADIAN_KIT_LLM_TIMEOUT harus angka.") from exc
    if not 0 < timeout <= 600:
        raise LLMError("RADIAN_KIT_LLM_TIMEOUT harus di antara 0 dan 600 detik.")
    return LLMConfig(
        provider=provider,
        model=e.get("RADIAN_KIT_LLM_MODEL", "").strip(),
        base_url=e.get("RADIAN_KIT_LLM_BASE_URL", "").strip(),
        api_key_env=e.get("RADIAN_KIT_LLM_API_KEY_ENV", "").strip(),
        timeout=timeout,
    )


def _user_agent() -> str:
    from radian_kit import __version__

    # User-Agent bawaan Python ("Python-urllib/x") diblokir sebagian CDN (mis. Cloudflare -> HTTP 403).
    return f"radian-kit/{__version__}"


def _error_detail(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read(4096)
        data = json.loads(raw)
        err = data.get("error", data) if isinstance(data, dict) else data
        msg = err.get("message") if isinstance(err, dict) else err
        return str(msg or "").strip()[:200]
    except (OSError, ValueError, AttributeError):
        return ""


def _http_post(url: str, headers: dict[str, str], body: bytes | None, timeout: float) -> bytes:
    """POST JSON, atau GET bila ``body`` None."""
    headers = {"User-Agent": _user_agent(), "Accept": "application/json", **headers}
    req = urllib.request.Request(url, data=body, headers=headers, method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data: bytes = resp.read(MAX_RESPONSE + 1)
    except urllib.error.HTTPError as exc:
        detail = _error_detail(exc)
        raise LLMError(f"LLM menjawab HTTP {exc.code}" + (f": {detail}" if detail else ".")) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError(f"LLM tidak dapat dihubungi: {getattr(exc, 'reason', exc)}") from exc
    if len(data) > MAX_RESPONSE:
        raise LLMError("Jawaban LLM terlalu besar.")
    return data


def _json(raw: bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMError("Jawaban LLM bukan JSON.") from exc
    if not isinstance(data, dict):
        raise LLMError("Jawaban LLM tidak berbentuk objek JSON.")
    return data


class OffClient:
    def complete(self, prompt: str, *, system: str | None = None) -> str:
        raise LLMDisabled("AI dinonaktifkan (RADIAN_KIT_LLM_PROVIDER=off).")


class OllamaClient:
    def __init__(self, cfg: LLMConfig, transport: Transport = _http_post):
        if not cfg.model:
            raise LLMError("RADIAN_KIT_LLM_MODEL wajib diisi untuk Ollama.")
        self.url = _check_url(cfg.base_url or DEFAULT_OLLAMA_URL, require_loopback=True)
        self.cfg, self._send = cfg, transport

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        payload: dict[str, Any] = {"model": self.cfg.model, "prompt": prompt, "stream": False}
        if system:
            payload["system"] = system
        raw = self._send(
            f"{self.url}/api/generate",
            {"Content-Type": "application/json"},
            json.dumps(payload).encode(),
            self.cfg.timeout,
        )
        text = _json(raw).get("response")
        if not isinstance(text, str):
            raise LLMError("Jawaban Ollama tidak memuat teks.")
        return text

    def models(self) -> list[str]:
        raw = self._send(f"{self.url}/api/tags", {}, None, self.cfg.timeout)
        items = _json(raw).get("models")
        return sorted({m["name"] for m in items or [] if isinstance(m, dict) and isinstance(m.get("name"), str)})


class ByokClient:
    """API kompatibel OpenAI (``/chat/completions``) dengan kunci pribadi dari variabel lingkungan."""

    def __init__(self, cfg: LLMConfig, env: Mapping[str, str] | None = None, transport: Transport = _http_post):
        if not (cfg.model and cfg.base_url and cfg.api_key_env):
            raise LLMError("BYOK memerlukan RADIAN_KIT_LLM_MODEL, _BASE_URL, dan _API_KEY_ENV.")
        self.url = _check_url(cfg.base_url, require_loopback=False)
        key = (os.environ if env is None else env).get(cfg.api_key_env, "")
        if not key:
            raise LLMError(f"Variabel lingkungan {cfg.api_key_env} kosong; kunci API tidak ditemukan.")
        self._key, self.cfg, self._send = key, cfg, transport

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        raw = self._send(
            f"{self.url}/chat/completions",
            {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"},
            json.dumps({"model": self.cfg.model, "messages": messages}).encode(),
            self.cfg.timeout,
        )
        try:
            text = _json(raw)["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Jawaban BYOK tidak memuat teks.") from exc
        if not isinstance(text, str):
            raise LLMError("Jawaban BYOK tidak memuat teks.")
        return text

    def models(self) -> list[str]:
        """Daftar model dari ``GET {base_url}/models`` (format OpenAI: ``data[].id``)."""
        raw = self._send(f"{self.url}/models", {"Authorization": f"Bearer {self._key}"}, None, self.cfg.timeout)
        items = _json(raw).get("data")
        if not isinstance(items, list):
            raise LLMError("Jawaban /models tidak berformat OpenAI (tidak ada 'data').")
        return sorted({m["id"] for m in items if isinstance(m, dict) and isinstance(m.get("id"), str)})


def get_client(
    cfg: LLMConfig | None = None, *, env: Mapping[str, str] | None = None, transport: Transport | None = None
) -> LLMClient:
    """Pabrik klien; ``off`` mengembalikan klien yang menolak dengan ``LLMDisabled`` (bukan galat konfigurasi)."""
    cfg = cfg or load_config(env)
    send = transport or _http_post
    if cfg.provider == "off":
        return OffClient()
    if cfg.provider == "ollama":
        return OllamaClient(cfg, send)
    return ByokClient(cfg, env, send)
