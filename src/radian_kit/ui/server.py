"""Server HTTP lokal Visual Board: 127.0.0.1, port acak, token sesi, cookie ``SameSite=Strict``, tanpa CORS."""

from __future__ import annotations

import hmac
import json
import re
import secrets
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from radian_kit.core.bundled import ensure_official_workspace
from radian_kit.core.db import StateDB
from radian_kit.ui.ai_service import AIError, mcp_info, mcp_test
from radian_kit.ui.page import render_page
from radian_kit.ui.service import DOMAIN_ERRORS, Service, ServiceError

COOKIE = "rk_session"
HEADER = "X-Session-Token"
MAX_BODY = 1_000_000
#: Body yang ditolak (terlalu besar) tetap dibaca lalu dibuang sampai batas ini, agar klien selesai
#: mengirim sebelum respons dikirim (tanpa itu macOS/Linux memutus koneksi: BrokenPipe/ECONNRESET).
MAX_DRAIN = 8 * MAX_BODY


class BoardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        db_path: Path | None,
        *,
        port: int = 0,
        service: Service | None = None,
        token: str | None = None,
        reload: bool = False,
    ):
        super().__init__(("127.0.0.1", port), _Handler)
        self.db_path = db_path
        self.token = token or secrets.token_urlsafe(32)  # token tetap hanya untuk mode --reload
        self.reload = reload
        self.service = service or Service()

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def launch_url(self) -> str:
        return f"{self.base_url}/?token={self.token}"

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.serve_forever, name="radian-kit-ui", daemon=True)
        t.start()
        return t


Route = tuple[str, "re.Pattern[str]", Callable[..., dict[str, Any]]]


def _routes(svc: Service) -> list[Route]:
    def r(method: str, pattern: str, fn: Callable[..., dict[str, Any]]) -> Route:
        return method, re.compile(f"^{pattern}$"), fn

    return [
        r("GET", r"/api/ping", lambda db, q, b: {"boot": svc.boot_id}),
        r("GET", r"/api/projects", lambda db, q, b: svc.projects(db)),
        r(
            "GET",
            r"/api/catalog",
            lambda db, q, b: svc.catalog(
                db, workspace=q.get("workspace"), q=q.get("q", ""), category=q.get("category")
            ),
        ),
        r("GET", r"/api/catalog/object", lambda db, q, b: svc.object_detail(db, _need(q, "ref"))),
        r("GET", r"/api/catalog/object/tree", lambda db, q, b: svc.object_tree(db, _need(q, "ref"))),
        r("GET", r"/api/catalog/object/file", lambda db, q, b: svc.object_file(db, _need(q, "ref"), _need(q, "path"))),
        r(
            "POST",
            r"/api/catalog/object/file",
            lambda db, q, b: svc.save_object_file(db, _need(b, "ref"), _need(b, "path"), b.get("content")),
        ),
        r("POST", r"/api/catalog/object/fork", lambda db, q, b: svc.fork_object(db, _need(b, "ref"), b.get("slug"))),
        r(
            "POST",
            r"/api/objects/new",
            lambda db, q, b: svc.create_object(
                db, _need(b, "slug"), b.get("type") or "ui-copy", b.get("title"), b.get("workspace")
            ),
        ),
        r("GET", r"/api/catalog/design", lambda db, q, b: svc.design_preview(db, _need(q, "ref"))),
        r("GET", r"/api/presets", lambda db, q, b: svc.presets(db)),
        r("POST", r"/api/presets", lambda db, q, b: svc.save_preset(db, b)),
        r("POST", r"/api/presets/(?P<pid>[a-z0-9-]+)/delete", lambda db, q, b, pid: svc.delete_preset(db, pid)),
        r("GET", r"/api/workspaces", lambda db, q, b: svc.workspaces(db)),
        r(
            "POST",
            r"/api/workspaces",
            lambda db, q, b: svc.add_workspace(db, _need(b, "source"), b.get("namespace"), b.get("trust")),
        ),
        r("POST", r"/api/workspaces/(?P<ns>[a-z0-9-]+)/sync", lambda db, q, b, ns: svc.sync_workspace(db, ns)),
        r("GET", r"/api/ai", lambda db, q, b: svc.ai.state(db)),
        r("POST", r"/api/ai/profiles", lambda db, q, b: svc.ai.save_profile(db, b)),
        r("POST", r"/api/ai/profiles/(?P<pid>[a-z0-9-]+)/delete", lambda db, q, b, pid: svc.ai.delete_profile(db, pid)),
        r("POST", r"/api/ai/active", lambda db, q, b: svc.ai.activate(db, b.get("id"))),
        r("POST", r"/api/ai/test", lambda db, q, b: svc.ai.test(db, _need(b, "id"))),
        r("POST", r"/api/ai/probe", lambda db, q, b: svc.ai.probe(db, b)),
        r(
            "POST",
            r"/api/ai/analyze",
            lambda db, q, b: svc.ai.analyze(
                db,
                _need(b, "ref"),
                include_files=bool(b.get("include_files")),
                consent=bool(b.get("consent")),
                preview=bool(b.get("preview")),
            ),
        ),
        r("GET", r"/api/mcp", lambda db, q, b: mcp_info()),
        r("POST", r"/api/mcp/test", lambda db, q, b: mcp_test()),
        r("GET", r"/api/mcp-config", lambda db, q, b: svc.mcp_config()),
        r(
            "POST",
            r"/api/projects/init",
            lambda db, q, b: svc.plan_init(
                db,
                path=_need(b, "path"),
                template=_need(b, "template"),
                name=b.get("name"),
                add=b.get("add", []),
                params=b.get("params"),
            ),
        ),
        r("GET", r"/api/projects/(?P<pid>\d+)/recipe", lambda db, q, b, pid: svc.recipe(db, int(pid))),
        r("POST", r"/api/projects/(?P<pid>\d+)/recipe", lambda db, q, b, pid: svc.recipe(db, int(pid))),
        r(
            "POST",
            r"/api/projects/(?P<pid>\d+)/plan",
            lambda db, q, b, pid: svc.plan_change(
                db, int(pid), add=b.get("add", []), remove=b.get("remove", []), params=b.get("params")
            ),
        ),
        r("POST", r"/api/projects/(?P<pid>\d+)/apply", lambda db, q, b, pid: svc.apply(db, _need(b, "plan_id"))),
        r("POST", r"/api/apply", lambda db, q, b: svc.apply(db, _need(b, "plan_id"))),
        r("POST", r"/api/projects/(?P<pid>\d+)/verify", lambda db, q, b, pid: svc.verify(db, int(pid))),
        r("GET", r"/api/projects/(?P<pid>\d+)/audit", lambda db, q, b, pid: svc.audit(db, int(pid))),
        r("POST", r"/api/projects/(?P<pid>\d+)/forget", lambda db, q, b, pid: svc.forget(db, int(pid))),
    ]


def _need(data: dict[str, Any], key: str) -> Any:
    value = data.get(key)
    if value in (None, ""):
        raise ServiceError(f"Kolom '{key}' wajib diisi.")
    return value


class _Handler(BaseHTTPRequestHandler):
    server: BoardServer
    server_version = "radian-kit-ui"
    _body_read = False
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    # ------------------------------------------------------------------ util

    def _send(self, status: int, body: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
        if not self._body_read and self._content_length() != 0:
            # Galat dini (401/403/413/415...): body belum dibaca. Baca lalu buang dulu (tanpa itu soket
            # ditutup dengan data belum terbaca -> RST: BrokenPipe/ECONNRESET/WinError 10053 di klien),
            # lalu tutup koneksi agar sisa body tidak mengotori permintaan berikutnya (keep-alive).
            self._drain(self._content_length())
            self.close_connection = True
            extra = {**(extra or {}), "Connection": "close"}
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict[str, Any]) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status: int, code: str, message: str) -> None:
        self._json(status, {"error": {"code": code, "message": message}})

    def _host_ok(self) -> bool:
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.port}", f"localhost:{self.server.port}")

    def _cookie_ok(self) -> bool:
        jar = SimpleCookie(self.headers.get("Cookie", ""))
        morsel = jar.get(COOKIE)
        return bool(morsel) and hmac.compare_digest(morsel.value, self.server.token)  # type: ignore[union-attr]

    def _header_ok(self) -> bool:
        return hmac.compare_digest(self.headers.get(HEADER, ""), self.server.token)

    # ---------------------------------------------------------------- metode

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._error(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", "Metode tidak didukung.")

    do_DELETE = do_PATCH = do_PUT

    def _dispatch(self, method: str) -> None:
        if not self._host_ok():  # cegah DNS rebinding
            return self._error(HTTPStatus.FORBIDDEN, "bad_host", "Host tidak diizinkan.")
        url = urlsplit(self.path)
        if url.path == "/":
            return self._index(method, url.query)
        if not url.path.startswith("/api/"):
            return self._error(HTTPStatus.NOT_FOUND, "not_found", "Halaman tidak ditemukan.")
        if not (self._cookie_ok() and self._header_ok()):
            return self._error(HTTPStatus.UNAUTHORIZED, "unauthorized", "Sesi tidak valid; buka ulang dari aplikasi.")
        if method == "POST":
            origin = self.headers.get("Origin")
            if origin is not None and origin != self.server.base_url:
                return self._error(HTTPStatus.FORBIDDEN, "bad_origin", "Asal permintaan tidak diizinkan.")
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "bad_type", "Gunakan application/json.")
        body = self._body() if method == "POST" else {}
        if body is None:
            return
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        for m, pattern, fn in _routes(self.server.service):
            hit = pattern.match(url.path)
            if hit and m == method:
                return self._call(fn, query, body, hit.groupdict())
        known = any(p.match(url.path) for _m, p, _f in _routes(self.server.service))
        if known:
            return self._error(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", "Metode tidak didukung.")
        self._error(HTTPStatus.NOT_FOUND, "not_found", "Endpoint tidak ditemukan.")

    def _content_length(self) -> int:
        """Nilai Content-Length; -1 bila tidak valid."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return -1
        return length if length >= 0 else -1

    def parse_request(self) -> bool:
        self._body_read = False  # handler dipakai ulang untuk tiap permintaan di koneksi keep-alive
        return super().parse_request()

    def _drain(self, length: int) -> None:
        """Baca lalu buang body yang ditolak (dibatasi MAX_DRAIN) agar klien selesai mengirim."""
        if 0 < length <= MAX_DRAIN:
            remaining = length
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
        self._body_read = True

    def _body(self) -> dict[str, Any] | None:
        length = self._content_length()
        if length < 0 or length > MAX_BODY:
            self._error(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too_large", "Isi permintaan tidak valid atau terlalu besar."
            )
            return None
        raw = self.rfile.read(length) if length else b"{}"
        self._body_read = True
        try:
            data = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._error(HTTPStatus.BAD_REQUEST, "bad_json", "JSON tidak valid.")
            return None
        if not isinstance(data, dict):
            self._error(HTTPStatus.BAD_REQUEST, "bad_json", "Isi permintaan harus berupa objek JSON.")
            return None
        return data

    def _call(self, fn: Callable[..., dict[str, Any]], query: dict, body: dict, args: dict[str, str]) -> None:
        try:
            with StateDB(self.server.db_path) as db:
                ensure_official_workspace(db)
                result = fn(db, query, body, **args)
        except (ServiceError, AIError) as exc:
            return self._error(exc.status, exc.code, str(exc))
        except DOMAIN_ERRORS as exc:
            return self._error(HTTPStatus.CONFLICT, type(exc).__name__, str(exc))
        except (TypeError, ValueError) as exc:
            return self._error(HTTPStatus.BAD_REQUEST, "bad_request", f"Permintaan tidak valid: {exc}")
        except Exception:  # jangan membocorkan jejak tumpukan ke klien
            return self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "internal", "Terjadi kesalahan internal.")
        self._json(HTTPStatus.OK, result)

    def _index(self, method: str, query: str) -> None:
        if method != "GET":
            return self._error(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", "Metode tidak didukung.")
        supplied = parse_qs(query).get("token", [""])[0]
        cookie = f"{COOKIE}={self.server.token}; Path=/; HttpOnly; SameSite=Strict"
        if supplied:
            if not hmac.compare_digest(supplied, self.server.token):
                return self._error(HTTPStatus.FORBIDDEN, "bad_token", "Token tidak valid.")
            return self._send(HTTPStatus.FOUND, b"", "text/plain", {"Location": "/", "Set-Cookie": cookie})
        if not self._cookie_ok():
            return self._error(HTTPStatus.UNAUTHORIZED, "unauthorized", "Buka lewat `radian-kit ui`.")
        nonce = secrets.token_urlsafe(16)
        html = render_page(self.server.token, nonce, reload=self.server.reload).encode("utf-8")
        csp = (
            f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; "
            "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        )
        self._send(HTTPStatus.OK, html, "text/html; charset=utf-8", {"Content-Security-Policy": csp})
