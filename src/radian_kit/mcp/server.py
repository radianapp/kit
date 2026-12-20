"""Server MCP lokal via stdio (JSON-RPC 2.0, satu pesan JSON per baris). Tanpa dependensi tambahan.

Hanya ``initialize``, ``ping``, ``tools/list``, dan ``tools/call`` yang dilayani. Tidak ada tool shell,
tidak ada akses jaringan. stdout khusus protokol; log ke stderr.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import IO, Any

from radian_kit import __version__
from radian_kit.core.bundled import ensure_official_workspace
from radian_kit.core.db import StateDB
from radian_kit.mcp.tools import Tools

SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_LINE = 5 * 1024 * 1024

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602


class McpServer:
    def __init__(self, db_path: Path | None = None, tools: Tools | None = None):
        self.db_path = db_path
        self.tools = tools or Tools()

    # ---------------------------------------------------------------- protokol

    def handle(self, message: Any) -> dict[str, Any] | None:
        """Proses satu pesan JSON-RPC; ``None`` untuk notifikasi (tanpa balasan)."""
        if (
            not isinstance(message, dict)
            or message.get("jsonrpc") != "2.0"
            or not isinstance(message.get("method"), str)
        ):
            return _error(
                message.get("id") if isinstance(message, dict) else None, INVALID_REQUEST, "Permintaan tidak valid."
            )
        method, mid = message["method"], message.get("id")
        is_notification = "id" not in message
        params = message.get("params") or {}
        if not isinstance(params, dict):
            return None if is_notification else _error(mid, INVALID_PARAMS, "params harus berupa objek.")
        if is_notification:
            return None  # mis. notifications/initialized, notifications/cancelled
        if not isinstance(mid, (str, int)) or isinstance(mid, bool):
            return _error(None, INVALID_REQUEST, "id harus berupa teks atau angka.")
        if method == "initialize":
            wanted = params.get("protocolVersion")
            version = wanted if wanted in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
            return _ok(
                mid,
                {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "radian-kit", "version": __version__},
                    "instructions": "Panggil plan_project sebelum apply_project; minta konfirmasi pengguna.",
                },
            )
        if method == "ping":
            return _ok(mid, {})
        if method == "tools/list":
            return _ok(
                mid,
                {
                    "tools": [
                        {"name": n, "description": desc, "inputSchema": schema}
                        for n, (schema, desc, _fn) in self.tools.registry.items()
                    ]
                },
            )
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            if not isinstance(name, str):
                return _error(mid, INVALID_PARAMS, "params.name wajib berupa teks.")
            if name not in self.tools.registry:
                return _error(mid, INVALID_PARAMS, f"Tool tidak dikenal: {name}")
            try:
                with StateDB(self.db_path) as db:
                    ensure_official_workspace(db)
                    result = self.tools.call(db, name, args)
            except Exception:
                result = {"status": "error", "human_summary": "State database tidak dapat dibuka."}
            return _ok(
                mid,
                {
                    "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                    "structuredContent": result,
                    "isError": result.get("status") == "error",
                },
            )
        return _error(mid, METHOD_NOT_FOUND, f"Metode tidak didukung: {method}")

    def handle_line(self, line: str) -> str | None:
        if len(line) > MAX_LINE:
            return json.dumps(_error(None, INVALID_REQUEST, "Pesan terlalu besar."))
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            return json.dumps(_error(None, PARSE_ERROR, "JSON tidak valid."))
        if isinstance(message, list):  # batch tidak didukung (dihapus dari MCP 2025-06-18)
            return json.dumps(_error(None, INVALID_REQUEST, "Batch tidak didukung."))
        reply = self.handle(message)
        return None if reply is None else json.dumps(reply, ensure_ascii=False)

    def serve(self, stdin: IO[str] | None = None, stdout: IO[str] | None = None) -> None:
        stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
        for raw in stdin:
            line = raw.strip()
            if not line:
                continue
            out = self.handle_line(line)
            if out is not None:
                stdout.write(out + "\n")
                stdout.flush()


def _ok(mid: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _error(mid: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}
