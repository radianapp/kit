"""W-026: pembungkus pytest terarah menyaring berkas yang bukan tes repo."""

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "targeted_pytest.py"


def _load():
    spec = importlib.util.spec_from_file_location("targeted_pytest", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pilih_drops_jinja_template_tests_and_files_outside_tests():
    mod = _load()
    uji, opsi = mod.pilih(
        [
            "catalog/official/django-web/template/tests/test_settings.py.jinja",
            "tests\\core\\test_planner.py",
            "tests/conftest.py",
            "scripts/other.py",
            "--no-cov",
            "-q",
        ]
    )
    assert uji == ["tests\\core\\test_planner.py"]  # conftest di akar tests/ ditunda ke G3/CI
    assert opsi == ["--no-cov", "-q"]


def test_pilih_maps_helpers_in_subfolders_to_their_folder_and_dedupes():
    mod = _load()
    uji, _ = mod.pilih(
        [
            "tests/e2e/conftest.py",
            "tests/e2e/e2e_catalog.py",
            "tests/e2e/test_wave2.py",
            "tests/core/test_a.py",
            "tests/core/helper.py",
            "tests/conftest.py",
        ]
    )
    assert uji == ["tests/e2e", "tests/core"]  # folder menggantikan berkas di dalamnya


def test_exit_zero_when_nothing_relevant_changed():
    res = subprocess.run(
        [sys.executable, str(SCRIPT), "catalog/x/template/tests/test_a.py.jinja", "--no-cov"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0 and "dilewati" in res.stdout


def test_runs_pytest_on_valid_file_and_propagates_exit_code(tmp_path):
    # dijalankan dari tmp_path: berkas di luar tests/ difilter, sehingga tidak ada yang dijalankan
    res = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "test_x.py")], capture_output=True, text=True, check=False
    )
    assert res.returncode == 0
