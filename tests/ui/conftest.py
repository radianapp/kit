from __future__ import annotations

import http.client
import json
from urllib.parse import urlsplit

import pytest
from catalog_builder import FakeRunner, build_catalog

from radian_kit.adapters.django import DjangoAdapter
from radian_kit.core.db import StateDB
from radian_kit.core.workspaces import add_workspace, sync_workspace
from radian_kit.ui import service as service_mod
from radian_kit.ui.server import BoardServer
from radian_kit.ui.service import Service


@pytest.fixture
def board(tmp_path, monkeypatch):
    """Server nyata di thread + katalog @official dummy; adapter Django memakai runner palsu."""
    runner = FakeRunner()
    monkeypatch.setattr(
        service_mod,
        "get_adapter",
        lambda stack, project_root=None: DjangoAdapter(project_root, runner=runner, run_checks=False),
    )
    db_path = tmp_path / "home" / "state.db"
    with StateDB(db_path) as db:
        ws = build_catalog(tmp_path / "ws")
        add_workspace(db, str(ws), namespace="official", trust_level="official")
        assert sync_workspace(db, "official").errors == []
    server = BoardServer(db_path, service=Service())
    server.start_background()
    client = Client(server)
    client.tmp, client.db_path, client.ws = tmp_path, db_path, tmp_path / "ws"
    yield client
    server.shutdown()
    server.server_close()


class Client:
    def __init__(self, server: BoardServer):
        self.server = server
        self.cookie = ""

    def login(self) -> None:
        status, headers, _ = self.raw("GET", f"/?token={self.server.token}", auth=False)
        assert status == 302 and headers["Location"] == "/"
        self.cookie = headers["Set-Cookie"].split(";")[0]

    def raw(self, method, path, body=None, *, auth=True, headers=None, host=None, ctype="application/json"):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=10)
        h = dict(headers or {})
        if self.cookie:
            h["Cookie"] = self.cookie
        if auth:
            h.setdefault("X-Session-Token", self.server.token)
        if host:
            h["Host"] = host
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            h["Content-Type"] = ctype
        conn.request(method, path, body=data, headers=h)
        resp = conn.getresponse()
        out = resp.read()
        conn.close()
        return resp.status, {k: v for k, v in resp.getheaders()}, out

    def call(self, method, path, body=None, **kw):
        status, _h, out = self.raw(method, path, body, **kw)
        return status, json.loads(out or b"{}")

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, {} if body is None else body, **kw)

    def make_project(self, *add, name="Portal"):
        status, plan = self.post(
            "/api/projects/init",
            {"path": str(self.tmp / "proj"), "template": "@official/django-web", "name": name, "add": list(add)},
        )
        assert status == 200 and plan["status"] == "ok", plan
        status, res = self.post("/api/apply", {"plan_id": plan["plan_id"]})
        assert status == 200, res
        return res["project_id"]


@pytest.fixture
def client(board):
    board.login()
    return board


def host_of(url: str) -> str:
    return urlsplit(url).netloc
