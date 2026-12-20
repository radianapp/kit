# ruff: noqa: F811
from __future__ import annotations

import json

import pytest
from test_cli_project import cli  # noqa: F401  (fixture dipakai ulang)


def _ids(cli_run):
    return {p["id"]: p for p in json.loads(cli_run("preset", "list", "--json").output)}


def test_list_has_builtin_django(cli):
    p = _ids(cli)["django"]
    assert p["builtin"] and p["template"] == "django-web" and "dasa-ui-base" in p["slugs"]


def test_save_show_remove_user_preset(cli):
    cli("preset", "save", "nata", "--title", "Nata", "-t", "django-web", "--add", "dasa-ui-base", "--add", "auth-rbac")
    p = _ids(cli)["nata"]
    assert not p["builtin"] and p["slugs"] == ["dasa-ui-base", "auth-rbac"]
    out = cli("preset", "show", "nata").output
    assert "@official/django-web" in out and "@official/auth-rbac" in out
    cli("preset", "remove", "nata")
    assert "nata" not in _ids(cli)


def test_save_from_copies_and_overrides_builtin(cli):
    cli("preset", "save", "crud-cepat", "--from", "crud-cepat", "--add", "dasa-ui-base")
    p = _ids(cli)["crud-cepat"]
    assert not p["builtin"] and p["slugs"] == ["dasa-ui-base"]


def test_builtin_cannot_be_removed_and_bad_input_rejected(cli):
    assert "bawaan" in cli("preset", "remove", "django", expect=1).output
    assert "tidak valid" in cli("preset", "save", "Bad Id", "--title", "x", expect=1).output
    assert "tidak valid" in cli("preset", "save", "ok", "--add", "BAD!", expect=1).output


def test_init_with_preset_and_dot_in_empty_folder(cli, monkeypatch):
    cli("preset", "save", "nata", "-t", "django-web", "--add", "dasa-ui-base", "--add", "modal-crud-htmx")
    cli.root.mkdir()
    monkeypatch.chdir(cli.root)
    out = cli("init", ".", "--preset", "nata", "--name", "Nata", "-y").output
    assert "Selesai" in out
    kit = (cli.root / "kit.yaml").read_text(encoding="utf-8")
    assert "dasa-ui-base" in kit and "modal-crud-htmx" in kit and "name: Nata" in kit


def test_init_dash_t_accepts_preset_name_and_extra_add(cli):
    cli("preset", "save", "nata", "-t", "django-web", "--add", "dasa-ui-base")
    cli("init", str(cli.root), "-t", "nata", "--add", "audit-log", "-y")
    kit = (cli.root / "kit.yaml").read_text(encoding="utf-8")
    assert "dasa-ui-base" in kit and "audit-log" in kit


def test_init_requires_template_or_preset_and_reports_missing_component(cli):
    assert "Template Utama wajib" in cli("init", str(cli.root), expect=1).output
    assert "tidak ada di katalog" in cli("init", str(cli.root), "--preset", "django", "-y", expect=1).output
    assert not cli.root.exists()


@pytest.mark.parametrize("bad", ["{rusak", '{"presets": [{"id": "x"}]}'])
def test_corrupt_presets_file_gives_clear_error(cli, bad):
    (cli.tmp / "presets.json").write_text(bad, encoding="utf-8")
    assert "presets.json" in cli("preset", "list", expect=1).output
