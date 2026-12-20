from __future__ import annotations

import os
import shutil
import subprocess
import sys

import pytest
import yaml
from e2e_catalog import REPO

from radian_kit.core.db import StateDB, backup_path, restore_backup
from radian_kit.core.workspaces import add_workspace, get_object, sync_workspace

BASH = shutil.which("bash")
PWSH = shutil.which("pwsh") or shutil.which("powershell")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120, **kw)


# --- backup / restore state.db ---------------------------------------------------------------


def test_state_db_backup_restore_rebuilds_full_catalog_and_projects(lab, tmp_path):
    root = lab.build("proj", "django-web", add=("dasa-ui-base", "auth-rbac"))
    db_path = lab.db.path
    before = {r["slug"] for r in lab.db.find_kit_objects()}
    projects = lab.db.conn.execute("SELECT root_path FROM managed_projects").fetchall()
    audits = len(lab.db.list_audit_events())
    lab.db.close()

    from radian_kit.core.db import _make_backup

    _make_backup(db_path)
    for suffix in ("", "-wal", "-shm"):
        (db_path.with_name(db_path.name + suffix)).unlink(missing_ok=True)  # simulasi state.db hilang
    restore_backup(db_path)
    with StateDB(db_path) as db:
        assert {r["slug"] for r in db.find_kit_objects()} == before
        assert [r["root_path"] for r in db.conn.execute("SELECT root_path FROM managed_projects")] == [
            p["root_path"] for p in projects
        ]
        assert len(db.list_audit_events()) == audits
        assert get_object(db, "@official/django-web").slug == "django-web"
    assert backup_path(db_path).is_file() and root.is_dir()


def test_state_db_rebuilds_from_project_files_after_total_loss(lab, tmp_path):
    """Skenario docs/08: state.db hilang total; workspace didaftarkan ulang, proyek tetap lolos verify."""
    from radian_kit.core.verifier import verify_project

    root = lab.build("proj", "django-web", add=("dasa-ui-base",))
    lab.db.close()
    fresh = StateDB(tmp_path / "baru" / "state.db")
    try:
        add_workspace(fresh, str(REPO / "catalog" / "official"), namespace="official", trust_level="official")
        assert sync_workspace(fresh, "official").errors == []
        report = verify_project(root, lab.adapter(root), db=fresh)
        assert report.ok and report.health_status == "healthy"
    finally:
        fresh.close()


# --- skrip operasional -------------------------------------------------------------------------


def versions(root):
    import re

    py = (root / "pyproject.toml").read_text(encoding="utf-8")
    init = (root / "src" / "radian_kit" / "__init__.py").read_text(encoding="utf-8")
    return (
        re.search(r'^version = "([^"]+)"', py, re.M).group(1),
        re.search(r'^__version__ = "([^"]+)"', init, re.M).group(1),
    )


@pytest.mark.skipif(not BASH, reason="bash tidak tersedia")
def test_bump_version_sh(repo_copy):
    env = {**os.environ, "RADIAN_KIT_ROOT": str(repo_copy)}
    script = str(REPO / "scripts" / "bump-version.sh")
    ok = run([BASH, script, "9.8.7"], env=env)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert versions(repo_copy) == ("9.8.7", "9.8.7") and "-> 9.8.7" in ok.stdout
    assert run([BASH, script, "1.0.0-rc.1"], env=env).returncode == 0 and versions(repo_copy) == ("1.0.0-rc.1",) * 2
    for bad in ("1.0", "v1.0.0", "1.0.0; rm -rf /", ""):
        r = run([BASH, script, bad], env=env)
        assert r.returncode == 2 and versions(repo_copy) == ("1.0.0-rc.1",) * 2
    assert run([BASH, script], env=env).returncode == 2


@pytest.mark.skipif(not BASH, reason="bash tidak tersedia")
def test_bump_version_sh_refuses_ambiguous_version_lines(repo_copy):
    init = repo_copy / "src" / "radian_kit" / "__init__.py"
    init.write_text(init.read_text(encoding="utf-8") + '__version__ = "x"\n', encoding="utf-8")
    r = run(
        [BASH, str(REPO / "scripts" / "bump-version.sh"), "2.0.0"],
        env={**os.environ, "RADIAN_KIT_ROOT": str(repo_copy)},
    )
    assert r.returncode == 1 and versions(repo_copy)[0] == versions(REPO)[0]  # tidak ada yang berubah


@pytest.mark.skipif(not PWSH, reason="PowerShell tidak tersedia")
def test_bump_version_ps1(repo_copy):
    env = {**os.environ, "RADIAN_KIT_ROOT": str(repo_copy)}
    script = str(REPO / "scripts" / "bump-version.ps1")
    base = [PWSH, "-NoProfile", "-File", script]
    ok = run([*base, "-Version", "9.8.7"], env=env)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert versions(repo_copy) == ("9.8.7", "9.8.7")
    assert run([*base, "-Version", "1.0"], env=env).returncode == 2 and versions(repo_copy) == ("9.8.7", "9.8.7")


@pytest.mark.skipif(not BASH, reason="bash tidak tersedia")
def test_dev_local_sh_syntax_and_missing_uv_message(tmp_path):
    assert run([BASH, "-n", str(REPO / "scripts" / "dev-local.sh")]).returncode == 0
    assert run([BASH, "-n", str(REPO / "scripts" / "bump-version.sh")]).returncode == 0
    r = run([BASH, str(REPO / "scripts" / "dev-local.sh")], env={"PATH": "/nonexistent", "HOME": str(tmp_path)})
    assert r.returncode != 0


@pytest.mark.skipif(not PWSH, reason="PowerShell tidak tersedia")
def test_ps1_scripts_parse(tmp_path):
    for name in ("dev-local.ps1", "bump-version.ps1"):
        cmd = (
            "$e=$null;[System.Management.Automation.Language.Parser]::ParseFile("
            f"'{REPO / 'scripts' / name}',[ref]$null,[ref]$e)|Out-Null;if($e.Count){{$e|Out-String|Write-Error;exit 1}}"
        )
        assert run([PWSH, "-NoProfile", "-Command", cmd]).returncode == 0, name


def test_scripts_inventory_and_readme():
    names = {p.name for p in (REPO / "scripts").iterdir()}
    assert {"bump-version.ps1", "bump-version.sh", "dev-local.ps1", "dev-local.sh", "README.md"} <= names
    readme = (REPO / "scripts" / "README.md").read_text(encoding="utf-8")
    assert all(n in readme for n in ("bump-version", "dev-local", "RADIAN_KIT_ROOT"))


# --- CI & rilis ------------------------------------------------------------------------------


def load_workflow(name):
    data = yaml.safe_load((REPO / ".github" / "workflows" / name).read_text(encoding="utf-8"))
    data["on"] = data.pop(True, data.get("on"))  # PyYAML membaca kunci `on` sebagai True
    return data


def test_ci_matrix_covers_three_os_and_two_pythons_with_required_steps():
    ci = load_workflow("ci.yml")
    job = ci["jobs"]["test"]
    assert set(job["strategy"]["matrix"]["os"]) == {"ubuntu-latest", "macos-latest", "windows-latest"}
    assert job["strategy"]["matrix"]["python"] == ["3.12", "3.13"] and job["strategy"]["fail-fast"] is False
    steps = "\n".join(str(s.get("run", "")) for s in job["steps"])
    assert "ruff check" in steps and "--cov-fail-under=85" in steps and "--cov=radian_kit.core" in steps
    assert "-m e2e" in steps and "uv sync --locked" in steps
    assert ci["permissions"] == {"contents": "read"}
    django_steps = "\n".join(str(s.get("run", "")) for s in ci["jobs"]["e2e-django"]["steps"])
    assert "real_django" in django_steps and "django-allauth" in django_steps


def test_release_uses_oidc_trusted_publishing_without_static_tokens():
    text = (REPO / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    wf = load_workflow("release.yml")
    assert wf["jobs"]["publish"]["permissions"] == {"id-token": "write"}
    assert "pypa/gh-action-pypi-publish" in text and "password:" not in text and "PYPI_TOKEN" not in text
    assert wf["permissions"] == {"contents": "read"}
    assert "radian_kit.__version__" in text  # tag harus sama dengan versi paket


def test_cli_entrypoint_runs_and_reports_version():
    r = run([sys.executable, "-m", "radian_kit.cli.main", "--version"])
    assert r.returncode == 0 and "radian-kit" in r.stdout
