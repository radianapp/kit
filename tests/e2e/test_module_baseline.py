"""Baseline regresi per modul (QA-011..QA-015): modul terpasang lewat alur nyata, Python-nya valid, proyek sehat."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from radian_kit.cli.main import app
from radian_kit.core.verifier import verify_project

# modul -> (template, komponen yang membawanya, folder modul di proyek hasil)
MODULES = {
    "apps.api": ("django-api", (), "apps/api"),
    "apps.crud_ui": ("django-web", ("dasa-ui-base", "modal-crud-htmx"), "apps/crud_ui"),
    "apps.pages": ("django-web", ("dasa-ui-base", "landing-legal-pages"), "apps/pages"),
    "apps.toast_ui": ("django-web", ("dasa-ui-base", "toast-notifications"), "apps/toast_ui"),
}


@pytest.mark.parametrize("module", sorted(MODULES))
def test_module_installs_compiles_and_project_is_healthy(lab, module):
    template, add, folder = MODULES[module]
    root = lab.build(module.replace(".", "-"), template, add=add)
    mod_dir = root.joinpath(*folder.split("/"))
    assert mod_dir.is_dir(), f"{folder} tidak terpasang"
    py_files = sorted(mod_dir.rglob("*.py"))
    assert py_files, f"{folder} tidak berisi berkas Python"
    for f in py_files:
        compile(f.read_text(encoding="utf-8"), str(f), "exec")  # sintaks valid; tanpa menjalankan kode
    report = verify_project(root, lab.adapter(root), db=lab.db)
    assert report.ok and report.health_status == "healthy", report.human_summary


def test_cli_radian_kit_exposes_core_commands():
    """cli.radian_kit: peta perintah publik tidak boleh hilang diam-diam."""
    out = CliRunner().invoke(app, ["--help"], env={"COLUMNS": "200", "NO_COLOR": "1"})
    assert out.exit_code == 0
    for cmd in ("init", "add", "remove", "verify", "workspace", "preset", "ai", "mcp", "ui", "new-object"):
        assert cmd in out.output, cmd
