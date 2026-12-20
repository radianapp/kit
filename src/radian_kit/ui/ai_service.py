"""Layanan AI & MCP untuk Visual Board: profil koneksi, uji koneksi, analisis objek, dan uji MCP.

Prinsip: AI hanya opsional dan tidak pernah dipanggil oleh operasi inti. Analisis selalu didahului
pratinjau data yang akan dikirim; mengirim ke host non-loopback wajib persetujuan eksplisit.
API Key: ditempel pengguna lalu disimpan terenkripsi (``ai_secrets``), atau dari variabel lingkungan.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from radian_kit.adapters import ai_secrets
from radian_kit.adapters import ai_settings as ais
from radian_kit.adapters.llm import LLMError, Transport, get_client
from radian_kit.core import object_files as of
from radian_kit.core.db import StateDB

MAX_FILES = 8
MAX_FILE_CHARS = 8000
MAX_TOTAL_CHARS = 24000
_SECRET_NAME = re.compile(r"((^|/)\.env|\.pem$|\.key$|(^|/)secrets?/|credential|token)", re.I)

SYSTEM_PROMPT = (
    "Kamu asisten yang menjelaskan sebuah objek katalog radian-kit kepada pengembang. "
    "Jawab dalam Bahasa Indonesia yang ringkas dengan judul: Fungsi, Yang dipasang ke proyek, "
    "Prasyarat dan risiko, Cara memakai, Saran perubahan. Hanya berpegang pada data yang diberikan; "
    "bila tidak cukup data, katakan terus terang."
)


class AIError(Exception):
    """Galat yang aman ditampilkan (status HTTP ditentukan pemanggil)."""

    def __init__(self, message: str, status: int = 409, code: str = "ai_error"):
        super().__init__(message)
        self.status, self.code = status, code


class AIService:
    def __init__(self, transport: Transport | None = None):
        self.transport = transport  # disuntik tes; None = HTTP nyata
        self._session_keys: dict[str, str] = {}  # hanya di memori proses

    # ---------------------------------------------------------------- profil

    def state(self, db: StateDB) -> dict[str, Any]:
        profiles, active = ais.list_profiles(db)
        return {
            "active": active,
            "profiles": [self._public(p, db) for p in profiles],
            "note": "API Key disimpan terenkripsi di komputer ini (Windows: DPAPI) dan tidak ditampilkan lagi.",
        }

    def _public(self, p: ais.Profile, db: StateDB) -> dict[str, Any]:
        stored = ai_secrets.has_key(db, p.id)
        if p.kind == "ollama":
            key = "tidak perlu"
        elif p.id in self._session_keys:
            key = "kunci sesi (memori)"
        elif stored:
            key = "API Key tersimpan"
        elif p.api_key_env and os.environ.get(p.api_key_env):
            key = f"variabel {p.api_key_env} terisi"
        else:
            key = "API Key BELUM diisi"
        return {
            "id": p.id,
            "name": p.name,
            "kind": p.kind,
            "model": p.model,
            "base_url": p.base_url,
            "api_key_env": p.api_key_env,
            "host": p.host,
            "local": p.is_local,
            "key_status": key,
            "key_ready": p.is_local
            or p.id in self._session_keys
            or stored
            or bool(p.api_key_env and os.environ.get(p.api_key_env)),
        }

    def save_profile(self, db: StateDB, body: Mapping[str, Any]) -> dict[str, Any]:
        p = ais.Profile(
            id=str(body.get("id", "")).strip(),
            name=str(body.get("name", "")).strip(),
            kind=str(body.get("kind", "")).strip(),
            model=str(body.get("model", "")).strip(),
            base_url=str(body.get("base_url", "") or "").strip(),
            api_key_env=str(body.get("api_key_env", "") or "").strip(),
        )
        ais.save_profile(db, p)
        api_key = body.get("api_key") or body.get("session_key")
        if isinstance(api_key, str) and api_key.strip():
            if p.kind != "byok":
                raise AIError("API Key hanya untuk profil OpenAI Kompatibel.")
            try:
                ai_secrets.save_key(db, p.id, api_key.strip())
            except OSError as exc:
                raise AIError("API Key tidak dapat disimpan; kunci dipakai selama sesi ini saja.") from exc
            self._session_keys.pop(p.id, None)
        elif body.get("clear_session_key"):
            self._session_keys.pop(p.id, None)
            ai_secrets.delete_key(db, p.id)
        return self.state(db)

    def delete_profile(self, db: StateDB, pid: str) -> dict[str, Any]:
        ais.remove_profile(db, pid)
        self._session_keys.pop(pid, None)
        ai_secrets.delete_key(db, pid)
        return self.state(db)

    def activate(self, db: StateDB, pid: str | None) -> dict[str, Any]:
        ais.set_active(db, pid or None)
        return self.state(db)

    # ---------------------------------------------------------------- panggilan

    def _call(self, db: StateDB, p: ais.Profile, prompt: str, system: str | None) -> str:
        env: Mapping[str, str] = os.environ
        cfg = p.to_config()
        key = self._session_keys.get(p.id) or ai_secrets.load_key(db, p.id)
        if key:
            env = {**os.environ, cfg.api_key_env: key}
        if p.kind == "byok" and not env.get(cfg.api_key_env):
            raise AIError("API Key belum diisi. Buka Ubah pada profil lalu tempel API Key.", 409, "key_missing")
        try:
            client = get_client(cfg, env=env, transport=self.transport)
            return client.complete(prompt, system=system)
        except LLMError as exc:
            msg = self._redact(str(exc), key, os.environ.get(cfg.api_key_env or "_"))
            raise AIError(msg, 502, "llm_error") from exc

    def probe(self, db: StateDB, body: Mapping[str, Any]) -> dict[str, Any]:
        """Uji kunci dari dialog (sebelum disimpan) dan ambil daftar model yang tersedia.

        Kunci diambil dari ``api_key`` (baru ditempel) atau, bila kosong, kunci tersimpan profil ``id``.
        Bila ``/models`` tidak ada (404) dan Base URL belum berakhiran ``/v1``, coba ``/v1`` dan sarankan.
        """
        kind = str(body.get("kind", "byok")).strip()
        pid = str(body.get("id", "") or "").strip()
        base = str(body.get("base_url", "") or "").strip().rstrip("/")
        p = ais.Profile(id=pid or "probe", name="probe", kind=kind, model="probe", base_url=base)
        ais.validate(p)
        key = str(body.get("api_key", "") or "").strip()
        if kind == "byok" and not key and pid:
            key = self._session_keys.get(pid) or ai_secrets.load_key(db, pid)
        if kind == "byok" and not key:
            raise AIError("Tempel API Key dulu, lalu tekan Uji & Muat Model.", 409, "key_missing")
        t0 = time.monotonic()
        tried = [base] if kind == "ollama" or base.endswith("/v1") else [base, base + "/v1"]
        last: AIError | None = None
        for url in tried:
            cfg = ais.Profile(id=p.id, name="probe", kind=kind, model="probe", base_url=url).to_config(timeout=20)
            env = {cfg.api_key_env: key} if key else {}
            try:
                client = get_client(cfg, env=env, transport=self.transport)
                models = client.models()  # type: ignore[attr-defined]
            except LLMError as exc:
                last = AIError(self._redact(str(exc), key), 502, "llm_error")
                if "HTTP 404" in str(exc):
                    continue
                raise last from exc
            return {
                "ok": True,
                "models": models,
                "count": len(models),
                "base_url": url,
                "base_url_changed": url != base,
                "ms": int((time.monotonic() - t0) * 1000),
                "host": p.host,
            }
        assert last is not None
        raise last

    @staticmethod
    def _redact(msg: str, *secrets: str | None) -> str:
        for secret in filter(None, secrets):
            msg = msg.replace(secret, "***")
        return msg

    def test(self, db: StateDB, pid: str) -> dict[str, Any]:
        p = ais.get_profile(db, pid)
        t0 = time.monotonic()
        reply = self._call(db, p, "Balas hanya dengan satu kata: OK", None)
        return {"ok": True, "reply": reply.strip()[:200], "ms": int((time.monotonic() - t0) * 1000), "host": p.host}

    # ---------------------------------------------------------------- analisis objek

    def _payload(self, db: StateDB, ref: str, include_files: bool) -> tuple[str, list[dict[str, Any]]]:
        h = of.open_object(db, ref)
        manifest = (h.folder / "kit-object.yaml").read_text(encoding="utf-8")
        parts = [f"## kit-object.yaml\n{manifest}"]
        sent: list[dict[str, Any]] = [{"path": "kit-object.yaml", "chars": len(manifest)}]
        if include_files:
            total = len(manifest)
            for f in of.tree(h.folder)["files"]:
                if len(sent) > MAX_FILES or total >= MAX_TOTAL_CHARS:
                    break
                if f["path"] == "kit-object.yaml" or _SECRET_NAME.search(f["path"]):
                    continue
                try:
                    text = of.read_file(h.folder, f["path"])["content"]
                except of.ObjectFilesError:
                    continue
                text = text[: min(MAX_FILE_CHARS, MAX_TOTAL_CHARS - total)]
                total += len(text)
                parts.append(f"## {f['path']}\n{text}")
                sent.append({"path": f["path"], "chars": len(text)})
        return "\n\n".join(parts), sent

    def analyze(self, db: StateDB, ref: str, *, include_files: bool, consent: bool, preview: bool) -> dict[str, Any]:
        p = ais.active_profile(db)
        if p is None:
            raise AIError(
                "AI nonaktif. Buka Pengaturan & AI, tambahkan profil, lalu pilih sebagai aktif.", 409, "ai_off"
            )
        text, sent = self._payload(db, ref, include_files)
        info = {"host": p.host, "model": p.model, "local": p.is_local, "files": sent, "chars": len(text)}
        if preview:
            return {**info, "system": SYSTEM_PROMPT, "prompt": text}
        if not p.is_local and not consent:
            raise AIError(
                f"Data akan dikirim ke {p.host}. Centang persetujuan setelah memeriksa pratinjau.",
                403,
                "consent_required",
            )
        return {**info, "answer": self._call(db, p, text, SYSTEM_PROMPT)}


# ------------------------------------------------------------------------ MCP


def _launcher() -> tuple[str, list[str], bool]:
    exe = shutil.which("radian-kit") or shutil.which("kit")
    if exe:
        return Path(exe).stem if Path(exe).stem in ("kit", "radian-kit") else "radian-kit", ["mcp"], True
    return sys.executable, ["-m", "radian_kit.cli.main", "mcp"], False


def mcp_info() -> dict[str, Any]:
    command, args, on_path = _launcher()
    cfg = {"mcpServers": {"radian-kit": {"command": command, "args": args}}}
    line = " ".join([command, *args])
    return {
        "config": cfg,
        "config_json": json.dumps(cfg, indent=2),
        "on_path": on_path,
        "command_line": line,
        "clients": [
            {
                "id": "claude-code",
                "name": "Claude Code",
                "how": "Jalankan perintah ini di terminal, di folder proyek yang ingin Anda kerjakan:",
                "text": f"claude mcp add radian-kit -- {line}",
            },
            {
                "id": "cursor",
                "name": "Cursor",
                "how": "Simpan sebagai .cursor/mcp.json di folder proyek (atau ~/.cursor/mcp.json):",
                "text": json.dumps(cfg, indent=2),
            },
            {
                "id": "antigravity",
                "name": "Antigravity / klien MCP lain",
                "how": "Tempel ke berkas pengaturan MCP klien (bagian mcpServers):",
                "text": json.dumps(cfg, indent=2),
            },
        ],
        "tools": [
            ["search_objects", "Cari objek katalog (hanya baca)."],
            ["get_object_info", "Detail satu objek (hanya baca)."],
            ["plan_project", "Rencanakan perubahan tanpa mengubah apa pun."],
            ["apply_project", "Terapkan rencana yang sudah disetujui (butuh plan_id)."],
            ["verify_project", "Periksa kesehatan proyek."],
            ["get_design_md", "Baca DESIGN.md gabungan."],
        ],
        "flow": [
            "Anda memasang pengaturan di agen AI (satu kali).",
            "Agen menjalankan 'radian-kit mcp' sebagai proses lokal di komputer Anda (bukan server internet).",
            "Agen memanggil alat: mencari objek, membuat rencana, lalu menerapkan dengan plan_id.",
            "Tidak ada akses shell bebas; objek komunitas butuh persetujuan eksplisit.",
        ],
    }


def mcp_test(timeout: float = 20.0) -> dict[str, Any]:
    """Jalankan server MCP sesaat lewat stdio lalu daftar alatnya (membuktikan pemasangan berfungsi)."""
    command, args, _ = _launcher()
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    stdin = "".join(json.dumps(m) + "\n" for m in msgs)
    try:
        proc = subprocess.run(
            [command, *args], input=stdin, capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AIError(f"Server MCP tidak dapat dijalankan: {exc.__class__.__name__}", 502, "mcp_failed") from exc
    tools: list[str] = []
    version = ""
    for raw in proc.stdout.splitlines():
        try:
            m = json.loads(raw)
        except ValueError:
            continue
        res = m.get("result") or {}
        if m.get("id") == 1:
            version = (res.get("serverInfo") or {}).get("version", "")
        if m.get("id") == 2:
            tools = [t["name"] for t in res.get("tools", [])]
    if not tools:
        raise AIError("Server MCP berjalan tetapi tidak mengembalikan daftar alat.", 502, "mcp_failed")
    return {"ok": True, "tools": tools, "version": version}
