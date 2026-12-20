from __future__ import annotations

import re


def test_index_requires_token_then_sets_strict_cookie(board):
    assert board.raw("GET", "/", auth=False)[0] == 401
    assert board.raw("GET", "/?token=salah", auth=False)[0] == 403
    status, headers, _ = board.raw("GET", f"/?token={board.server.token}", auth=False)
    assert status == 302 and headers["Location"] == "/"
    cookie = headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Path=/" in cookie


def test_index_html_has_four_menus_csp_nonce_and_no_token_in_url(client):
    status, headers, body = client.raw("GET", "/", auth=False)
    html = body.decode()
    assert status == 200 and headers["Cache-Control"] == "no-store"
    for label in ("Proyek Saya", "Papan Perakitan", "Katalog & Workspace", "Pengaturan & AI"):
        assert label in html
    nonce = re.search(r"script nonce=\"([^\"]+)\"", html).group(1)
    csp = headers["Content-Security-Policy"]
    assert f"'nonce-{nonce}'" in csp and "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
    assert f'content="{client.server.token}"' in html and "token=" not in html
    for state in ("Buat Proyek Pertama", "skeleton", "Pratinjau Perubahan", "Terapkan Sekarang", "Cek Kecocokan"):
        assert state in html


def test_api_requires_cookie_and_header(board):
    assert board.get("/api/projects", auth=False)[0] == 401  # tanpa cookie & header
    board.login()
    assert board.get("/api/projects", auth=False)[0] == 401  # cookie saja tidak cukup (CSRF)
    board.cookie = ""
    assert board.get("/api/projects")[0] == 401  # header saja tidak cukup
    board.login()
    assert board.get("/api/projects", headers={"X-Session-Token": "salah"})[0] == 401
    assert board.get("/api/projects")[0] == 200


def test_rejects_foreign_host_and_origin(client):
    assert client.get("/api/projects", host="evil.example:80")[0] == 403
    assert client.post("/api/projects/1/verify", headers={"Origin": "http://evil.example"})[0] == 403
    assert client.get("/", host="evil.example", auth=False)[0] == 403
    ok_origin = {"Origin": client.server.base_url}
    assert client.post("/api/workspaces/official/sync", headers=ok_origin)[0] == 200


def test_post_validation(client):
    assert client.post("/api/workspaces/official/sync", ctype="text/plain")[0] == 415
    assert client.raw("POST", "/api/projects/init", b"{rusak", ctype="application/json")[0] == 400
    assert client.raw("POST", "/api/projects/init", b"[1]", ctype="application/json")[0] == 400
    big = b'{"x":"' + b"a" * 1_100_000 + b'"}'
    assert client.raw("POST", "/api/projects/init", big)[0] == 413
    s, body = client.post("/api/projects/init", {})
    assert s == 400 and "wajib" in body["error"]["message"]


def test_rejected_body_is_drained_and_connection_closed(client):
    """Body terlalu besar dibaca lalu dibuang sebelum 413 (tanpa BrokenPipe di macOS/Linux), dan koneksi ditutup."""
    import socket

    big = b'{"x":"' + b"a" * 1_100_000 + b'"}'
    sock = socket.create_connection(("127.0.0.1", client.server.port), timeout=10)
    head = (
        f"POST /api/projects/init HTTP/1.1\r\nHost: 127.0.0.1:{client.server.port}\r\n"
        f"Cookie: {client.cookie}\r\nX-Session-Token: {client.server.token}\r\n"
        f"Content-Type: application/json\r\nContent-Length: {len(big)}\r\n\r\n"
    ).encode()
    sock.sendall(head + big)  # gagal dengan BrokenPipe bila server membalas tanpa membaca body
    resp = b""
    while chunk := sock.recv(65536):
        resp += chunk
    sock.close()
    assert resp.startswith(b"HTTP/1.1 413") and b"Connection: close" in resp


def test_early_error_closes_connection_but_valid_post_keeps_alive(client):
    status, headers, _ = client.raw("POST", "/api/workspaces/official/sync", b"{}", ctype="text/plain")
    assert status == 415 and headers.get("Connection") == "close"  # body tidak dibaca
    status, headers, _ = client.raw("POST", "/api/projects/init", b"{rusak")
    assert status == 400 and headers.get("Connection") != "close"  # body sudah dibaca utuh


def test_routing_errors_and_methods(client):
    assert client.get("/api/tidak-ada")[0] == 404
    assert client.get("/halaman")[0] == 404
    assert client.post("/api/projects")[0] == 405  # rute ada tetapi metode salah
    assert client.raw("PUT", "/api/projects")[0] == 405
    assert client.raw("DELETE", "/api/projects")[0] == 405
    assert client.raw("POST", "/", {})[0] == 405


def test_binds_only_loopback_and_errors_hide_traces(client):
    assert client.server.server_address[0] == "127.0.0.1"
    s, body = client.get("/api/projects/999/audit")
    assert s == 404 and body["error"]["code"] == "project_not_found" and "Traceback" not in str(body)


def test_index_has_logo_favicon_allowed_by_csp(client):
    from radian_kit.ui.brand import logo_data_uri

    status, headers, body = client.raw("GET", "/", auth=False)
    html = body.decode()
    assert status == 200 and f'rel="icon" type="image/svg+xml" href="{logo_data_uri()}"' in html
    assert "img-src data:" in headers["Content-Security-Policy"]  # favicon & logo rel navigasi memakai data: URI
    assert "class:'logo',src:document.querySelector('link[rel=icon]').href" in html
