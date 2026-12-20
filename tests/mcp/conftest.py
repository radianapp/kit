from __future__ import annotations

import pytest
from catalog_builder import FakeRunner, build_catalog

from radian_kit.adapters.django import DjangoAdapter
from radian_kit.core.db import StateDB
from radian_kit.core.installer import Installer
from radian_kit.core.planner import plan_init
from radian_kit.core.workspaces import add_workspace, sync_workspace
from radian_kit.mcp import tools as tools_mod
from radian_kit.mcp.server import McpServer


class Env:
    def __init__(self, tmp_path, db_path, runner):
        self.tmp, self.db_path, self.runner = tmp_path, db_path, runner
        self.project = tmp_path / "proj"
        self.server = McpServer(db_path)
        self._id = 0

    def adapter(self, root=None):
        return DjangoAdapter(root or self.project, runner=self.runner, run_checks=False)

    def rpc(self, method, params=None):
        self._id += 1
        return self.server.handle({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}})

    def tool(self, name, **args):
        """Panggil tool lewat protokol; kembalikan (structuredContent, isError)."""
        reply = self.rpc("tools/call", {"name": name, "arguments": args})
        result = reply["result"]
        return result["structuredContent"], result["isError"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    runner = FakeRunner()
    monkeypatch.setattr(
        tools_mod,
        "get_adapter",
        lambda stack, project_root=None: DjangoAdapter(project_root, runner=runner, run_checks=False),
    )
    db_path = tmp_path / "home" / "state.db"
    with StateDB(db_path) as db:
        add_workspace(db, str(build_catalog(tmp_path / "ws")), namespace="official", trust_level="official")
        add_workspace(
            db, str(build_catalog(tmp_path / "ws2", ns="komunitas")), namespace="komunitas", trust_level="community"
        )
        for ns in ("official", "komunitas"):
            assert sync_workspace(db, ns).errors == []
    return Env(tmp_path, db_path, runner)


@pytest.fixture
def made(env):
    """Proyek terkelola (template + dasa-ui-base) yang sudah diterapkan."""
    with StateDB(env.db_path) as db:
        a = env.adapter()
        plan = plan_init(
            db, env.project, a, template="@official/django-web", name="Portal", add=["@official/dasa-ui-base"]
        )
        Installer(db, a).apply(plan, actor="cli")
    return env
