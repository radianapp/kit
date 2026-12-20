"""W-036: wheel hasil build berisi katalog @official dan bekerja di lingkungan bersih tanpa folder repo."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile

import pytest
from e2e_catalog import OFFICIAL, REPO

UV = shutil.which("uv")
pytestmark = pytest.mark.skipif(UV is None, reason="uv tidak terpasang")


def run(cmd, cwd, env=None, timeout=600):
    res = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    assert res.returncode == 0, f"{cmd}\n{res.stdout}\n{res.stderr}"
    return res


@pytest.fixture(scope="module")
def wheel(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    run([UV, "build", "--wheel", "--out-dir", str(out)], REPO)
    return next(out.glob("radian_kit-*.whl"))


@pytest.fixture(scope="module")
def clean_env(tmp_path_factory, wheel):
    """Venv baru (tanpa repo) berisi wheel; kembalikan (jalankan `kit`, folder kerja)."""
    base = tmp_path_factory.mktemp("clean")
    venv = base / "venv"
    run([UV, "venv", "--python", sys.executable, str(venv)], base)
    python = venv / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
    run([UV, "pip", "install", "--python", str(python), str(wheel)], base)
    env = {k: v for k, v in os.environ.items() if k not in {"VIRTUAL_ENV", "RADIAN_KIT_BUNDLED_CATALOG", "PYTHONPATH"}}
    env["NO_COLOR"] = "1"
    state = base / "state.db"

    def kit(*args, cwd=base):
        return run([str(python), "-m", "radian_kit.cli.main", "--db", str(state), *args], cwd, env)

    kit.python, kit.base, kit.env = python, base, env
    return kit


def test_wheel_contains_whole_official_catalog_with_template_names_intact(wheel):
    names = zipfile.ZipFile(wheel).namelist()
    packaged = [n for n in names if n.startswith("radian_kit/_catalog/official/")]
    manifests = {n.split("/")[3] for n in packaged if n.endswith("/kit-object.yaml")}
    assert manifests == {p.name for p in OFFICIAL.iterdir() if (p / "kit-object.yaml").is_file()}
    assert "radian_kit/_catalog/official/django-web/template/{% if use_docker %}Dockerfile{% endif %}.jinja" in names
    assert not [n for n in packaged if "__pycache__" in n or n.endswith(".pyc")]
    # ukuran dan checksum dicatat agar perubahan tak terduga terlihat di CI
    data = wheel.read_bytes()
    print(f"WHEEL {wheel.name} {len(data)} bytes sha256={hashlib.sha256(data).hexdigest()} files={len(names)}")


def test_clean_install_uses_packaged_catalog_not_the_repo(clean_env):
    res = subprocess.run(
        [
            str(clean_env.python),
            "-c",
            "import radian_kit.core.bundled as b; print(b.__file__); print(b.bundled_catalog_dir())",
        ],
        cwd=clean_env.base,
        env=clean_env.env,
        capture_output=True,
        text=True,
    )
    file_, catalog = res.stdout.strip().splitlines()
    assert "site-packages" in file_.replace("\\", "/") and "_catalog" in catalog and str(REPO) not in catalog


def test_official_is_registered_automatically_and_kit_init_django_works(clean_env):
    listing = clean_env("workspace", "list").stdout
    assert "official" in listing
    project = clean_env.base / "proyek"
    clean_env("init", str(project), "--preset", "django-minimal", "--name", "Toko Nata", "-y")
    assert (project / "kit.yaml").is_file() and (project / "templates" / "base.html").is_file()
    health = json.loads(clean_env("verify", "-p", str(project), "--json").stdout)
    assert health["health_status"] == "healthy", health
    state_dir = clean_env.base
    saved = json.loads((state_dir / "bundled.json").read_text(encoding="utf-8"))
    assert saved["version"] and "_catalog" in saved["source"].replace("\\", "/")


def test_full_django_preset_plans_from_bundled_catalog(clean_env):
    """Preset django (8 objek + template) harus teresolusi dari katalog bundel (dry-run: tanpa `uv add` jaringan)."""
    target = clean_env.base / "penuh"
    res = clean_env("init", str(target), "--preset", "django", "--name", "Toko Nata", "--dry-run")
    for slug in ("django-web", "auth-rbac", "audit-log", "modal-crud-htmx", "just-commands"):
        assert slug in res.stdout, res.stdout
    assert not (target / "kit.yaml").exists()
