from __future__ import annotations

import json

import pytest
from catalog_builder import FakeRunner, build_catalog
from typer.testing import CliRunner

from radian_kit.adapters.base import AdapterError
from radian_kit.adapters.django import DjangoAdapter
from radian_kit.cli import project as project_cli
from radian_kit.cli.main import app

runner = CliRunner()


@pytest.fixture
def cli(tmp_path, monkeypatch):
    fake = FakeRunner()

    def fake_adapter(stack, project_root=None):
        if stack != "django":
            raise AdapterError(f"Adapter '{stack}' tidak tersedia")
        return DjangoAdapter(project_root, runner=fake, run_checks=False)

    monkeypatch.setattr(project_cli, "get_adapter", fake_adapter)
    ws = build_catalog(tmp_path / "ws")
    db = str(tmp_path / "state.db")

    def run(*args, expect=0, input=None):
        result = runner.invoke(app, ["--db", db, *args], env={"COLUMNS": "250", "NO_COLOR": "1"}, input=input)
        assert result.exit_code == expect, result.output
        return result

    run("workspace", "add", str(ws), "-n", "official", "--trust", "official")
    run.fake, run.root, run.tmp = fake, tmp_path / "proj", tmp_path
    return run


def init(cli, *extra, expect=0):
    return cli("init", str(cli.root), "-t", "@official/django-web", "--name", "Portal", "-y", *extra, expect=expect)


def test_init_dry_run_changes_nothing(cli):
    out = cli(
        "init", str(cli.root), "-t", "@official/django-web", "--add", "modal-crud-htmx", "--dry-run", "--diff"
    ).output
    assert "plan_id: plan-" in out and "+<table></table>" in out
    assert not cli.root.exists()


def test_init_apply_then_verify_add_remove_flow(cli):
    out = init(cli, "--add", "modal-crud-htmx", "--param", "app_name=stok").output
    assert "Selesai" in out
    assert (cli.root / "apps/stok/templates/table.html").is_file()
    assert "Siap Dipakai" in cli("verify", "-p", str(cli.root)).output

    (cli.root / "templates/base.html").write_text("diubah", encoding="utf-8")
    out = cli("verify", "-p", str(cli.root)).output
    assert "Ada Perubahan Lokal" in out and "templates/base.html" in out

    out = cli("add", "audit-log", "-p", str(cli.root), "--yes").output
    assert "manage.py migrate" in out and "AUDIT_RETENTION_DAYS" in out
    assert [" ".join(c) for c in cli.fake.calls][:2] == [
        "uv add django-allauth>=65 django-auditlog",
        "uv add --dev pytest-django",
    ]
    bad = cli("verify", "-p", str(cli.root), expect=1).output
    assert "AUDIT_RETENTION_DAYS" in bad

    out = cli("remove", "@official/audit-log", "-p", str(cli.root), "-y").output
    assert "Data tabel lama" in out


def test_add_json_dry_run_and_blocked(cli):
    init(cli)
    data = json.loads(cli("add", "modal-crud-htmx", "-p", str(cli.root), "--dry-run", "--json").output)
    assert data["status"] == "ok" and data["plan_id"].startswith("plan-")
    assert data["files_to_add"] and data["wiring_changes"] == ["config/kit_urls.py"]
    blocked = cli("add", "@official/ghost", "-p", str(cli.root), "-y", expect=1).output
    assert "TIDAK BISA" in blocked
    conflict = cli("add", "django-web", "-p", str(cli.root), "-y", expect=1).output
    assert "BENTROK" in conflict


def test_confirmation_prompt(cli):
    init(cli)
    declined = cli("add", "auth-rbac", "-p", str(cli.root), input="n\n", expect=1)
    assert "Terapkan perubahan ini?" in declined.output
    assert "auth-rbac" not in (cli.root / "kit.lock.toml").read_text(encoding="utf-8")
    cli("add", "auth-rbac", "-p", str(cli.root), input="y\n")
    assert "auth-rbac" in (cli.root / "kit.lock.toml").read_text(encoding="utf-8")


def test_errors_are_friendly(cli):
    assert "adopsi belum didukung" in init_nonempty(cli)
    assert "bukan proyek radian-kit" in cli("add", "auth-rbac", "-p", str(cli.tmp), "-y", expect=1).output
    assert "bukan Template Utama" in cli("init", str(cli.tmp / "x1"), "-t", "auth-rbac", "-y", expect=1).output
    assert cli("init", str(cli.tmp / "x2"), "-t", "@official/django-web", "--param", "salah", "-y", expect=2)
    assert cli("init", str(cli.tmp / "x3"), "-t", "@official/django-web", "--stack", "rails", "-y", expect=1)


def init_nonempty(cli):
    cli.root.mkdir()
    (cli.root / "manage.py").write_text("x", encoding="utf-8")
    return cli("init", str(cli.root), "-t", "@official/django-web", "-y", expect=1).output


def test_verify_non_project_and_json(cli):
    out = cli("verify", "-p", str(cli.tmp / "tidak-ada"), expect=1).output
    assert "hilang" in out
    init(cli)
    data = json.loads(cli("verify", "-p", str(cli.root), "--json").output)
    assert data["health_status"] == "healthy" and data["wiring_ok"] is True


def test_detach_forget_and_audit_prune(cli):
    init(cli)
    assert "dihapus" in cli("detach", "-p", str(cli.root), "-y").output
    assert not (cli.root / "kit.yaml").exists() and (cli.root / "manage.py").exists()
    assert "bukan proyek radian-kit" in cli("detach", "-p", str(cli.root), "-y", expect=1).output
    assert cli("detach", "-p", str(cli.root), input="n\n", expect=1)

    init_dir = cli.tmp / "second"
    cli("init", str(init_dir), "-t", "@official/django-web", "--name", "Second", "-y")
    assert "dihapus dari daftar" in cli("projects", "forget", str(init_dir)).output
    assert "tidak ada di daftar" in cli("projects", "forget", str(init_dir)).output
    assert "catatan audit dihapus" in cli("audit", "prune", "--all").output
    assert cli("audit", "prune", expect=2)
    assert cli("audit", "prune", "--all", "--older-than-days", "5", expect=2)
    assert "0 catatan" in cli("audit", "prune", "--older-than-days", "90").output


def _publish_base_v11(cli):
    from catalog_builder import manifest, put_object

    put_object(
        cli.tmp / "ws",
        "dasa-ui-base-v11",
        manifest(
            "official",
            "dasa-ui-base",
            "ui-copy",
            {"copy_files": [{"src": "files/base.html", "dest": "templates/base.html"}]},
            version="1.1.0",
            parameters=[{"name": "brand", "label": "Merek", "type": "string", "default": "Aplikasi"}],
        ),
        {"files/base.html": "<title>[[ brand ]] v1.1</title>\n"},
    )
    cli("workspace", "sync", "official")


def test_upgrade_cli_dry_run_then_apply(cli):
    init(cli, "--add", "@official/dasa-ui-base")
    base = cli.root / "templates" / "base.html"
    before = base.read_text(encoding="utf-8")
    assert "terbaru" in cli("upgrade", "-p", str(cli.root)).output  # belum ada versi baru
    _publish_base_v11(cli)
    out = cli("upgrade", "-p", str(cli.root), "--dry-run", "--diff").output
    assert "Upgrade 1 komponen" in out and "v1.1" in out
    assert base.read_text(encoding="utf-8") == before  # dry-run tidak mengubah apa pun
    cli("upgrade", "dasa-ui-base", "-p", str(cli.root), "-y")
    assert "v1.1" in base.read_text(encoding="utf-8")
    assert "terbaru" in cli("upgrade", "-p", str(cli.root)).output  # idempoten


def test_upgrade_cli_unknown_ref_fails(cli):
    init(cli)
    out = cli("upgrade", "@official/audit-log", "-p", str(cli.root), expect=1).output
    assert "tidak terpasang" in out


def _git(root, *args):
    import subprocess

    cmd = ["git", "-c", "user.email=t@example.test", "-c", "user.name=Tester", "-c", "core.autocrlf=false", *args]
    subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=True)


def test_eject_pin_unpin_cli(cli):
    init(cli, "--add", "@official/dasa-ui-base")
    assert "Pin" in cli("pin", "dasa-ui-base", "-p", str(cli.root), "-f", "templates/base.html").output
    assert "Tidak ada perubahan" in cli("pin", "dasa-ui-base", "-p", str(cli.root), "-f", "templates/base.html").output
    assert "Unpin" in cli("unpin", "dasa-ui-base", "-p", str(cli.root)).output
    assert "Eject" in cli("eject", "dasa-ui-base", "-p", str(cli.root)).output
    assert "dilepas" in cli("pin", "dasa-ui-base", "-p", str(cli.root), expect=1).output
    assert "tidak terpasang" in cli("eject", "@official/audit-log", "-p", str(cli.root), expect=1).output


def test_rollback_cli_dry_run_then_apply(cli):
    init(cli)
    _git(cli.tmp, "init", "-q")
    _git(cli.tmp, "add", "-A")
    _git(cli.tmp, "commit", "-q", "-m", "awal")
    cli("add", "@official/dasa-ui-base", "-p", str(cli.root), "-y")
    base = cli.root / "templates" / "base.html"
    assert base.is_file()
    out = cli("rollback", "-p", str(cli.root), "--dry-run").output
    assert "Mengembalikan operasi" in out and base.is_file()  # dry-run tidak mengubah
    cli("rollback", "-p", str(cli.root), "-y")
    assert not base.exists()
    assert "init" in cli("rollback", "-p", str(cli.root), expect=1).output  # sisa operasi hanya init: tidak bisa


def test_validate_cli_passes_and_fails(cli):
    out = cli("validate", "@official/dasa-ui-base").output
    assert "LULUS" in out and "cabut bersih" in out
    js = json.loads(cli("validate", "@official/dasa-ui-base", "--json").output)
    assert js["status"] == "ok" and js["steps"][0]["name"] == "manifest"
    bad = cli("validate", "@official/tidak-ada", expect=1).output
    assert "GAGAL" in bad


def test_init_infers_adapter_stack_from_template(cli, monkeypatch):
    """W-033: `kit init -t @official/fastapi-api` memakai adapter fastapi tanpa `--stack`."""
    from catalog_builder import manifest, put_object

    ws = cli.tmp / "ws"
    put_object(
        ws,
        "fastapi-api",
        manifest(
            "official",
            "fastapi-api",
            "template",
            {"copier_source": "./template"},
            compatibility={"stack": "fastapi", "runtime": {"python": ">=3.12"}},
        ),
        {
            "template/copier.yml": "project_name:\n  type: str\n  default: Demo\n",
            "template/app/kit_registry.py": (
                "# Managed by radian-kit - jangan edit manual.\n"
                "KIT_ROUTERS: list[tuple[str, str, str]] = []\n"
                "KIT_MIDDLEWARES: list[str] = []\n"
                "KIT_LIFESPAN_HOOKS: list[str] = []\n"
            ),
        },
    )
    cli("workspace", "sync", "official")
    asked: list[str] = []
    from radian_kit.adapters.fastapi import FastApiAdapter

    def fake_adapter(stack, project_root=None):
        asked.append(stack)
        return FastApiAdapter(project_root, runner=cli.fake, run_checks=False)

    monkeypatch.setattr(project_cli, "get_adapter", fake_adapter)
    cli("init", str(cli.root), "-t", "@official/fastapi-api", "--name", "Api", "-y")
    assert asked == ["fastapi"]
    assert "stack: fastapi" in (cli.root / "kit.yaml").read_text(encoding="utf-8")
