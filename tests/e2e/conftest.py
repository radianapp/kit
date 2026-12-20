from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from catalog_builder import FakeRunner
from e2e_catalog import OFFICIAL, REPO, TEMPLATES, UI_ONLY, WAVE1  # noqa: F401  (diekspor untuk fixture)

from radian_kit.adapters.django import DjangoAdapter
from radian_kit.adapters.fastapi import FastApiAdapter
from radian_kit.adapters.flutter import FlutterAdapter
from radian_kit.core.db import StateDB
from radian_kit.core.installer import Installer
from radian_kit.core.planner import plan_change, plan_init
from radian_kit.core.workspaces import add_workspace, sync_workspace


def pytest_collection_modifyitems(items):
    for item in items:
        if "tests/e2e" in item.nodeid.replace("\\", "/"):
            item.add_marker(pytest.mark.e2e)


class Lab:
    """Workspace @official nyata dari repo + pembuat proyek (Copier nyata, `uv add` dipalsukan)."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.db = StateDB(tmp / "home" / "state.db")
        add_workspace(self.db, str(OFFICIAL), namespace="official", trust_level="official")
        self.report = sync_workspace(self.db, "official")
        self.runner = FakeRunner()

    def adapter(self, root: Path, stack: str | None = None) -> DjangoAdapter | FastApiAdapter | FlutterAdapter:
        """Adapter menurut stack proyek: dari kit.yaml bila ada, selain itu argumen ``stack`` (bawaan Django)."""
        if stack is None:
            kit = root / "kit.yaml"
            text = kit.read_text(encoding="utf-8") if kit.is_file() else ""
            stack = next((s for s in ("fastapi", "flutter") if f"stack: {s}" in text), "django")
        cls = {"fastapi": FastApiAdapter, "flutter": FlutterAdapter}.get(stack, DjangoAdapter)
        return cls(root, runner=self.runner, run_checks=False)

    def build(self, name: str, template: str, add=(), params=None, answers=None, title=None, stack=None) -> Path:
        """``name`` = nama folder; ``title`` = nama proyek (``--name``), bawaan sama dengan folder."""
        root = self.tmp / name
        a = self.adapter(root, stack)
        plan = plan_init(
            self.db,
            root,
            a,
            template=f"@official/{template}",
            name=title or name,
            answers=answers or {},
            add=[f"@official/{s}" for s in add],
            params=params or {},
        )
        assert plan.ok, plan.human_summary
        Installer(self.db, a).apply(plan, actor="cli")
        return root

    def change(self, root: Path, **kw):
        a = self.adapter(root)
        plan = plan_change(self.db, root, a, **kw)
        assert plan.ok, plan.human_summary
        Installer(self.db, a).apply(plan, actor="cli")


@pytest.fixture
def lab(tmp_path):
    lab = Lab(tmp_path)
    yield lab
    lab.db.close()


@pytest.fixture
def repo_copy(tmp_path):
    """Salinan minimal repo (pyproject + __init__) untuk menguji skrip versi tanpa menyentuh repo asli."""
    root = tmp_path / "repo"
    (root / "src" / "radian_kit").mkdir(parents=True)
    shutil.copy(REPO / "pyproject.toml", root / "pyproject.toml")
    shutil.copy(REPO / "src" / "radian_kit" / "__init__.py", root / "src" / "radian_kit" / "__init__.py")
    return root
