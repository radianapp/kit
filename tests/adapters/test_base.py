from __future__ import annotations

from importlib.metadata import EntryPoint

import pytest

from radian_kit.adapters import AdapterError, StackAdapter, discover_adapters, get_adapter
from radian_kit.adapters import base as base_mod
from radian_kit.adapters.base import CheckResult, FileChange, FileDiffPlan, check_object_id
from radian_kit.adapters.django import DjangoAdapter


class _Plugin:
    name = "fake"

    def __init__(self, **_):
        pass

    def detect(self, project_root): ...
    def validate_wiring(self, raw_wiring): ...
    def sync_packages(self, add, remove, dev=False, dry_run=True): ...
    def apply_wiring(self, project_root, object_id, wiring, dry_run=True): ...
    def revert_wiring(self, project_root, object_id, dry_run=True): ...
    def doctor(self, project_root): ...


class _NotAnAdapter:
    pass


def _patch_eps(monkeypatch, eps):
    monkeypatch.setattr(base_mod, "entry_points", lambda group: eps)


def _ep(name, target):
    return EntryPoint(name=name, value=target, group="radian_kit.adapters")


def test_django_builtin_and_protocol():
    assert isinstance(DjangoAdapter(), StackAdapter)
    assert not isinstance(_NotAnAdapter(), StackAdapter)
    assert "django" in discover_adapters().adapters
    assert isinstance(get_adapter("django"), DjangoAdapter)


def test_unknown_adapter_lists_installed():
    with pytest.raises(AdapterError, match="terpasang: django"):
        get_adapter("rails")


def test_plugin_discovered_via_entry_point(monkeypatch):
    _patch_eps(monkeypatch, [_ep("fake", f"{__name__}:_Plugin")])
    reg = discover_adapters()
    assert reg.adapters["fake"] is _Plugin
    assert isinstance(get_adapter("fake"), _Plugin)


def test_plugin_cannot_override_builtin(monkeypatch):
    _patch_eps(monkeypatch, [_ep("django", f"{__name__}:_Plugin")])
    reg = discover_adapters()
    assert reg.adapters["django"] is DjangoAdapter
    assert "bentrok" in reg.errors["django"]


def test_broken_plugin_is_isolated(monkeypatch):
    _patch_eps(monkeypatch, [_ep("broken", "modul_tidak_ada_xyz:Kelas")])
    reg = discover_adapters()
    assert "broken" in reg.errors
    with pytest.raises(AdapterError, match="ModuleNotFoundError"):
        get_adapter("broken")


def test_plugin_violating_contract_rejected(monkeypatch):
    _patch_eps(monkeypatch, [_ep("bad", f"{__name__}:_NotAnAdapter")])
    with pytest.raises(AdapterError, match="kontrak"):
        get_adapter("bad")


@pytest.mark.parametrize("bad", ["audit", "@Ns/x", "@ns/x\n# >>> evil", "@ns/", "@ns/a b", ""])
def test_object_id_validation(bad):
    with pytest.raises(AdapterError):
        check_object_id(bad)


def test_diff_models():
    c = FileChange("a.py", None, "x = 1\n")
    assert "/dev/null" in c.diff and "+x = 1" in c.diff
    c2 = FileChange("a.py", "x = 1\n", "x = 2\n")
    assert "-x = 1" in c2.diff and "a/a.py" in c2.diff
    plan = FileDiffPlan((c, c2))
    assert plan.changed and plan.paths == ("a.py", "a.py") and plan.diff
    assert not FileDiffPlan().changed
    assert CheckResult("n", "warn", "m").ok and not CheckResult("n", "fail", "m").ok
