from __future__ import annotations

import pytest
from pydantic import ValidationError

from radian_kit.adapters.base import AdapterError, StackAdapter, discover_adapters, get_adapter
from radian_kit.adapters.fastapi import FastApiAdapter, _parse, _render
from radian_kit.core.schemas import FastApiWiringSpec

REG = "app/kit_registry.py"
ITEMS = "@official/fastapi-items-example"
RID = "@official/fastapi-request-id"
ITEMS_W = {
    "routers": [{"module": "app.kit.items.router", "symbol": "router", "prefix": "/api/v1/items"}],
    "lifespan_hooks": ["app.kit.items.startup.init_items"],
}
RID_W = {"middlewares": ["app.kit.request_id.RequestIdMiddleware"]}
EMPTY = (
    "# Managed by radian-kit - jangan edit manual.\n"
    "KIT_ROUTERS: list[tuple[str, str, str]] = []\n"
    "KIT_MIDDLEWARES: list[str] = []\n"
    "KIT_LIFESPAN_HOOKS: list[str] = []\n"
)


def spec(**kw):
    return FastApiWiringSpec.model_validate(kw)


@pytest.fixture
def adapter(tmp_path):
    return FastApiAdapter(tmp_path, run_checks=False)


@pytest.fixture
def root(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / REG).write_text(EMPTY, encoding="utf-8")
    return tmp_path


def read(root):
    return (root / REG).read_text(encoding="utf-8")


def test_adapter_is_discoverable_and_follows_contract(tmp_path):
    assert "fastapi" in discover_adapters().adapters
    adapter = get_adapter("fastapi", project_root=tmp_path)
    assert isinstance(adapter, StackAdapter) and adapter.name == "fastapi"


def test_detect_requires_pyproject_main_and_dependency(tmp_path, adapter):
    assert not adapter.detect(tmp_path).matched
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nname="x"\ndependencies=["fastapi[standard]>=0.115"]\n')
    det = adapter.detect(tmp_path)
    assert det.matched and det.runtime_version == ">=0.115" and "dependency:fastapi" in det.evidence
    (tmp_path / "pyproject.toml").write_text('[project]\nname="x"\ndependencies=["flask"]\n')
    det = adapter.detect(tmp_path)
    assert not det.matched and "dependency:fastapi" in det.missing


def test_wiring_schema_rejects_unsafe_values():
    for bad in (
        {"routers": [{"module": "app;import os", "prefix": ""}]},
        {"routers": [{"module": "app.r", "prefix": "api"}]},
        {"routers": [{"module": "app.r", "prefix": "/a b"}]},
        {"routers": [{"module": "app.r", "symbol": "x y"}]},
        {"middlewares": ["a-b.C"]},
        {"lifespan_hooks": ["a", "a"]},
        {"routers": [{"module": "app.r"}, {"module": "app.r"}]},
    ):
        with pytest.raises(ValidationError):
            spec(**bad)
    assert spec(**ITEMS_W).routers[0].prefix == "/api/v1/items"


def test_apply_writes_marked_blocks_and_revert_restores_exactly(root, adapter):
    plan = adapter.apply_wiring(root, ITEMS, spec(**ITEMS_W), dry_run=False)
    assert plan.applied and plan.paths == (REG,)
    text = read(root)
    assert '("app.kit.items.router", "router", "/api/v1/items"),' in text
    assert '"app.kit.items.startup.init_items",' in text and f"# >>> radian-kit: {ITEMS}" in text
    adapter.apply_wiring(root, RID, spec(**RID_W), dry_run=False)
    assert len({o for b in _parse(read(root)).values() for o in b}) == 2
    adapter.revert_wiring(root, ITEMS, dry_run=False)
    adapter.revert_wiring(root, RID, dry_run=False)
    assert read(root) == EMPTY


def test_dry_run_and_idempotent_apply_do_not_write(root, adapter):
    plan = adapter.apply_wiring(root, ITEMS, spec(**ITEMS_W))
    assert plan.changed and not plan.applied and read(root) == EMPTY
    adapter.apply_wiring(root, ITEMS, spec(**ITEMS_W), dry_run=False)
    again = adapter.apply_wiring(root, ITEMS, spec(**ITEMS_W))
    assert not again.changed


def test_empty_wiring_does_not_touch_missing_registry(tmp_path, adapter):
    assert not adapter.apply_wiring(tmp_path, ITEMS, spec(), dry_run=False).changed
    assert not (tmp_path / REG).exists()
    assert not adapter.revert_wiring(tmp_path, ITEMS, dry_run=False).changed


def test_conflicting_prefix_between_objects_is_rejected(root, adapter):
    adapter.apply_wiring(root, ITEMS, spec(**ITEMS_W), dry_run=False)
    other = spec(routers=[{"module": "app.kit.other.router", "prefix": "/api/v1/items"}])
    with pytest.raises(AdapterError, match="sudah didaftarkan"):
        adapter.apply_wiring(root, "@official/other", other)


def test_parser_is_strict_and_never_overwrites_unknown_content(root, adapter):
    for bad in (
        EMPTY + "print('hi')\n",
        EMPTY.replace("KIT_MIDDLEWARES: list[str] = []\n", ""),
        EMPTY.replace("KIT_ROUTERS: list[tuple[str, str, str]] = []", "KIT_ROUTERS = []"),
        "# Managed by radian-kit - jangan edit manual.\nKIT_ROUTERS: list[tuple[str, str, str]] = [\n    x\n]\n",
    ):
        (root / REG).write_text(bad, encoding="utf-8")
        with pytest.raises(AdapterError):
            adapter.apply_wiring(root, ITEMS, spec(**ITEMS_W), dry_run=False)
        assert read(root) == bad  # tidak ditimpa


def test_render_parse_roundtrip_and_empty_file(root):
    adapter = FastApiAdapter(root, run_checks=False)
    adapter.apply_wiring(root, ITEMS, spec(**ITEMS_W), dry_run=False)
    text = read(root)
    assert _render(_parse(text)) == text
    assert _parse("") == {"routers": {}, "middlewares": {}, "lifespan_hooks": {}}


def test_crlf_registry_is_accepted(root, adapter):
    (root / REG).write_bytes(EMPTY.replace("\n", "\r\n").encode())
    assert adapter.apply_wiring(root, RID, spec(**RID_W)).changed


def test_sync_packages_plan_and_validation(adapter):
    plan = adapter.sync_packages(["httpx>=0.27"], ["old"], dev=True)
    assert plan.commands == (("uv", "add", "--dev", "httpx>=0.27"), ("uv", "remove", "--dev", "old"))
    with pytest.raises(AdapterError):
        adapter.sync_packages(["bad; rm -rf /"], [])


def test_sync_packages_runs_commands_through_runner(tmp_path):
    calls = []

    def runner(cmd, cwd, timeout):
        calls.append(cmd)
        return 0, ""

    adapter = FastApiAdapter(tmp_path, runner=runner)
    assert adapter.sync_packages(["httpx"], [], dry_run=False).executed and calls == [["uv", "add", "httpx"]]
    failing = FastApiAdapter(tmp_path, runner=lambda c, d, t: (1, "boom"))
    with pytest.raises(AdapterError, match="gagal"):
        failing.sync_packages(["httpx"], [], dry_run=False)


def test_doctor_reports_registry_and_hook(root, adapter):
    (root / "pyproject.toml").write_text('[project]\nname="x"\ndependencies=["fastapi>=0.115"]\n')
    (root / "app" / "main.py").write_text("from app.kit_loader import load_kit\n", encoding="utf-8")
    names = {r.name: r for r in adapter.doctor(root)}
    assert names["deteksi"].ok and names[f"registry:{REG}"].status == "ok"
    assert names["pengait:app/main.py"].status == "warn"  # kit_loader.py belum ada
    (root / "app" / "kit_loader.py").write_text("", encoding="utf-8")
    assert {r.name: r for r in adapter.doctor(root)}["pengait:app/main.py"].status == "ok"
    (root / REG).write_text("x = 1\n", encoding="utf-8")
    assert {r.name: r for r in adapter.doctor(root)}[f"registry:{REG}"].status == "fail"


def test_doctor_runs_project_checks_via_runner(root):
    (root / "pyproject.toml").write_text('[project]\nname="x"\ndependencies=["fastapi"]\n')
    (root / "app" / "main.py").write_text("", encoding="utf-8")
    seen = []

    def runner(cmd, cwd, timeout):
        seen.append(tuple(cmd))
        return (5, "") if cmd[-2:] == ["pytest", "-q"] or cmd[-1] == "-q" else (0, "")

    results = FastApiAdapter(root, runner=runner).doctor(root)
    assert any(r.name == "pytest" and r.status == "warn" for r in results) and len(seen) == 2
