from __future__ import annotations

import pytest
from pydantic import ValidationError

from radian_kit.adapters.base import AdapterError, StackAdapter, discover_adapters, get_adapter
from radian_kit.adapters.flutter import _REGISTRIES, FlutterAdapter, _parse, _render
from radian_kit.core.schemas import FlutterWiringSpec

ROUTES, PROVIDERS = "lib/kit/kit_routes.dart", "lib/kit/kit_providers.dart"
SET = "@official/flutter-settings-screen"
OTHER = "@official/other"
SETTINGS_W = {
    "routes": [
        {"path": "/settings", "import_uri": "package:demo/f/settings_screen.dart", "builder": "SettingsScreen"},
    ],
    "providers": [{"import_uri": "package:demo/f/settings_provider.dart", "symbol": "settingsProvider"}],
}
STUB_ROUTES = (
    "// Managed by radian-kit - jangan edit manual.\n"
    "import 'package:go_router/go_router.dart';\n\n"
    "final List<RouteBase> kitRoutes = <RouteBase>[];\n"
)
STUB_PROVIDERS = (
    "// Managed by radian-kit - jangan edit manual.\n"
    "import 'package:flutter_riverpod/flutter_riverpod.dart';\n\n"
    "final List<void Function(WidgetRef ref)> kitProviders = <void Function(WidgetRef ref)>[];\n"
)


def spec(**kw):
    return FlutterWiringSpec.model_validate(kw)


@pytest.fixture
def root(tmp_path):
    (tmp_path / "lib" / "kit").mkdir(parents=True)
    (tmp_path / ROUTES).write_text(STUB_ROUTES, encoding="utf-8")
    (tmp_path / PROVIDERS).write_text(STUB_PROVIDERS, encoding="utf-8")
    return tmp_path


@pytest.fixture
def adapter(root):
    return FlutterAdapter(root, run_checks=False)


def read(root, rel):
    return (root / rel).read_text(encoding="utf-8")


def test_adapter_is_discoverable_and_follows_contract(tmp_path):
    assert "flutter" in discover_adapters().adapters
    adapter = get_adapter("flutter", project_root=tmp_path)
    assert isinstance(adapter, StackAdapter) and adapter.name == "flutter"


def test_detect_reads_pubspec_and_requires_flutter_sdk(tmp_path):
    adapter = FlutterAdapter(tmp_path)
    assert not adapter.detect(tmp_path).matched
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "main.dart").write_text("void main() {}\n", encoding="utf-8")
    (tmp_path / "pubspec.yaml").write_text(
        "name: demo\nenvironment:\n  sdk: ^3.6.0\n  flutter: '>=3.27.0'\ndependencies:\n  flutter:\n    sdk: flutter\n",
        encoding="utf-8",
    )
    det = adapter.detect(tmp_path)
    assert det.matched and det.runtime_version == ">=3.27.0" and "dependency:flutter" in det.evidence
    (tmp_path / "pubspec.yaml").write_text("name: demo\ndependencies:\n  http: ^1.0.0\n", encoding="utf-8")
    det = adapter.detect(tmp_path)
    assert not det.matched and "dependency:flutter" in det.missing
    (tmp_path / "pubspec.yaml").write_text(": : bukan yaml [", encoding="utf-8")
    assert not adapter.detect(tmp_path).matched


def test_wiring_schema_rejects_unsafe_values():
    ok_route = {"path": "/a", "import_uri": "package:demo/a.dart", "builder": "AScreen"}
    for bad in (
        {"routes": [{**ok_route, "path": "settings"}]},
        {"routes": [{**ok_route, "path": "/a b"}]},
        {"routes": [{**ok_route, "path": "//a"}]},
        {"routes": [{**ok_route, "import_uri": "dart:io"}]},
        {"routes": [{**ok_route, "import_uri": "package:demo/a.dart'; evil();//"}]},
        {"routes": [{**ok_route, "builder": "aScreen"}]},
        {"routes": [{**ok_route, "builder": "A(); evil"}]},
        {"routes": [ok_route, ok_route]},
        {"providers": [{"import_uri": "package:demo/p.dart", "symbol": "a b"}]},
    ):
        with pytest.raises(ValidationError):
            spec(**bad)
    assert spec(routes=[{**ok_route, "path": "/u/:id"}]).routes[0].path == "/u/:id"


def test_apply_writes_marked_blocks_and_revert_restores_stub_exactly(root, adapter):
    plan = adapter.apply_wiring(root, SET, spec(**SETTINGS_W), dry_run=False)
    assert plan.applied and set(plan.paths) == {ROUTES, PROVIDERS}
    routes = read(root, ROUTES)
    assert "import 'package:demo/f/settings_screen.dart';" in routes and f"// >>> radian-kit: {SET}" in routes
    assert "GoRoute(path: '/settings', builder: (context, state) => const SettingsScreen())," in routes
    assert "  (ref) => ref.watch(settingsProvider)," in read(root, PROVIDERS)
    adapter.revert_wiring(root, SET, dry_run=False)
    assert read(root, ROUTES) == STUB_ROUTES and read(root, PROVIDERS) == STUB_PROVIDERS


def test_two_objects_roundtrip_and_independent_revert(root, adapter):
    adapter.apply_wiring(root, SET, spec(**SETTINGS_W), dry_run=False)
    other = spec(routes=[{"path": "/about", "import_uri": "package:demo/f/about.dart", "builder": "AboutScreen"}])
    adapter.apply_wiring(root, OTHER, other, dry_run=False)
    for reg in _REGISTRIES:
        text = read(root, reg.path)
        assert _render(reg, _parse(reg, text)) == text
    assert set(_parse(_REGISTRIES[0], read(root, ROUTES))) == {SET, OTHER}
    adapter.revert_wiring(root, SET, dry_run=False)
    assert set(_parse(_REGISTRIES[0], read(root, ROUTES))) == {OTHER}
    assert read(root, PROVIDERS) == STUB_PROVIDERS
    adapter.revert_wiring(root, OTHER, dry_run=False)
    assert read(root, ROUTES) == STUB_ROUTES


def test_dry_run_idempotence_and_noop_do_not_write(root, adapter):
    assert adapter.apply_wiring(root, SET, spec(**SETTINGS_W)).changed and read(root, ROUTES) == STUB_ROUTES
    adapter.apply_wiring(root, SET, spec(**SETTINGS_W), dry_run=False)
    assert not adapter.apply_wiring(root, SET, spec(**SETTINGS_W)).changed
    assert not adapter.apply_wiring(root, OTHER, spec()).changed
    assert not adapter.revert_wiring(root, OTHER, dry_run=False).changed


def test_missing_registry_files_are_created_only_when_wiring_exists(tmp_path):
    adapter = FlutterAdapter(tmp_path, run_checks=False)
    assert not adapter.apply_wiring(tmp_path, SET, spec(), dry_run=False).changed
    assert not (tmp_path / ROUTES).exists()
    adapter.apply_wiring(tmp_path, SET, spec(**SETTINGS_W), dry_run=False)
    assert (tmp_path / ROUTES).is_file() and (tmp_path / PROVIDERS).is_file()


def test_conflicting_route_or_provider_between_objects_is_rejected(root, adapter):
    adapter.apply_wiring(root, SET, spec(**SETTINGS_W), dry_run=False)
    dup_route = spec(routes=[{"path": "/settings", "import_uri": "package:demo/x.dart", "builder": "XScreen"}])
    with pytest.raises(AdapterError, match="sudah didaftarkan"):
        adapter.apply_wiring(root, OTHER, dup_route)
    dup_provider = spec(providers=[{"import_uri": "package:demo/x.dart", "symbol": "settingsProvider"}])
    with pytest.raises(AdapterError, match="sudah didaftarkan"):
        adapter.apply_wiring(root, OTHER, dup_provider)


def test_parser_is_strict_and_never_overwrites_unknown_content(root, adapter):
    bads = (
        STUB_ROUTES + "void evil() {}\n",
        STUB_ROUTES.replace("import 'package:go_router/go_router.dart';\n", ""),
        STUB_ROUTES.replace("[];", "[\n  x,\n];"),
        STUB_ROUTES.replace("\nfinal", "import 'dart:io';\nfinal"),
    )
    for bad in bads:
        (root / ROUTES).write_text(bad, encoding="utf-8")
        with pytest.raises(AdapterError):
            adapter.apply_wiring(root, SET, spec(**SETTINGS_W), dry_run=False)
        assert read(root, ROUTES) == bad  # tidak ditimpa


def test_crlf_registry_is_accepted(root, adapter):
    (root / ROUTES).write_bytes(STUB_ROUTES.replace("\n", "\r\n").encode())
    assert adapter.apply_wiring(root, SET, spec(**SETTINGS_W)).changed


def test_sync_packages_uses_pub_syntax_and_validates(adapter):
    plan = adapter.sync_packages(["http:^1.2.0", "intl"], ["old_pkg:^1.0.0"])
    assert plan.commands == (("flutter", "pub", "add", "http:^1.2.0", "intl"), ("flutter", "pub", "remove", "old_pkg"))
    dev = adapter.sync_packages(["mocktail"], [], dev=True)
    assert dev.commands == (("flutter", "pub", "add", "dev:mocktail"),)
    for bad in ("Bad-Name", "http; rm -rf /", "http:>=1.0.0 <2.0.0"):
        with pytest.raises(AdapterError):
            adapter.sync_packages([bad], [])


def test_sync_packages_runs_through_runner(tmp_path):
    calls = []

    def runner(cmd, cwd, timeout):
        calls.append(cmd)
        return 0, ""

    adapter = FlutterAdapter(tmp_path, runner=runner)
    assert adapter.sync_packages(["http"], [], dry_run=False).executed
    assert calls == [["flutter", "pub", "add", "http"]]
    with pytest.raises(AdapterError, match="gagal"):
        FlutterAdapter(tmp_path, runner=lambda c, d, t: (1, "boom")).sync_packages(["http"], [], dry_run=False)


def test_doctor_reports_registry_hooks_and_runs_checks(root):
    (root / "pubspec.yaml").write_text("name: demo\ndependencies:\n  flutter:\n    sdk: flutter\n", encoding="utf-8")
    (root / "lib" / "main.dart").write_text("", encoding="utf-8")
    names = {r.name: r for r in FlutterAdapter(root, run_checks=False).doctor(root)}
    assert names["deteksi"].ok and names[f"registry:{ROUTES}"].status == "ok"
    assert names["pengait:app_router"].status == "warn"
    (root / "lib" / "core" / "router").mkdir(parents=True)
    (root / "lib" / "core" / "router" / "app_router.dart").write_text("import '../../kit/kit_routes.dart';")
    assert {r.name: r for r in FlutterAdapter(root, run_checks=False).doctor(root)}["pengait:app_router"].status == "ok"
    (root / PROVIDERS).write_text("x\n", encoding="utf-8")
    assert {r.name: r for r in FlutterAdapter(root, run_checks=False).doctor(root)}[
        f"registry:{PROVIDERS}"
    ].status == "fail"
    seen = []

    def runner(cmd, cwd, timeout):
        seen.append(tuple(cmd))
        return (1, "Test directory not found") if cmd[1] == "test" else (0, "")

    results = FlutterAdapter(root, runner=runner).doctor(root)
    assert seen == [("flutter", "analyze"), ("flutter", "test")]
    assert {r.name: r.status for r in results if r.name.startswith("flutter")} == {
        "flutter analyze": "ok",
        "flutter test": "warn",
    }
