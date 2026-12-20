from __future__ import annotations

import hashlib

import pytest

from radian_kit.adapters.base import AdapterError
from radian_kit.adapters.django import _REGISTRIES, DjangoAdapter, _parse
from radian_kit.core.schemas import DjangoWiringSpec

AUDIT = "@official/audit-log"
AUTH = "@official/auth-rbac"
APPS, URLS, MW = "config/kit_apps.py", "config/kit_urls.py", "config/kit_middleware.py"


def wiring(**kw):
    return DjangoWiringSpec.model_validate(kw)


AUDIT_W = {
    "django_apps": ["kit_audit"],
    "url_includes": [{"prefix": "audit/", "module": "kit_audit.urls"}],
    "middleware": ["kit_audit.middleware.AuditMiddleware"],
}


def read(root, rel):
    return (root / rel).read_text(encoding="utf-8")


def snapshot(root, *rels):
    return {r: hashlib.sha256((root / r).read_bytes()).hexdigest() for r in rels}


@pytest.fixture
def adapter(project):
    return DjangoAdapter(project, run_checks=False)


# --- deteksi -------------------------------------------------------------------


def test_detect_django_project(adapter, project):
    d = adapter.detect(project)
    assert d.matched and d.stack == "django"
    assert d.runtime_version == ">=5.2,<7.0"
    assert set(d.evidence) >= {"manage.py", "pyproject.toml", "dependency:django"}


def test_detect_negative_cases(adapter, tmp_path):
    empty = tmp_path / "e"
    empty.mkdir()
    d = adapter.detect(empty)
    assert not d.matched and set(d.missing) == {"manage.py", "pyproject.toml"}
    (empty / "manage.py").write_text("x", encoding="utf-8")
    (empty / "pyproject.toml").write_text("[project]\ndependencies = ['djangorestframework']\n", encoding="utf-8")
    d = adapter.detect(empty)
    assert d.matched and d.runtime_version is None  # 'djangorestframework' bukan django
    (empty / "pyproject.toml").write_text("bukan toml [[", encoding="utf-8")
    assert adapter.detect(empty).runtime_version is None


# --- apply: dry-run & idempotensi --------------------------------------------------


def test_dry_run_writes_nothing_but_shows_diff(adapter, project):
    plan = adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W))
    assert plan.dry_run and not plan.applied and plan.changed
    assert set(plan.paths) == {APPS, URLS, MW}
    assert '+    "kit_audit",' in plan.diff
    assert not (project / "config" / "kit_apps.py").exists()


def test_apply_creates_registry_files_with_expected_symbols(adapter, project):
    plan = adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    assert plan.applied and not plan.dry_run
    assert read(project, APPS) == (
        "# Managed by radian-kit - jangan edit manual.\n"
        "KIT_INSTALLED_APPS: list[str] = [\n"
        "    # >>> radian-kit: @official/audit-log\n"
        '    "kit_audit",\n'
        "    # <<< radian-kit: @official/audit-log\n"
        "]\n"
    )
    urls = read(project, URLS)
    assert "from django.urls import include, path" in urls
    assert "KIT_URLPATTERNS = [\n" in urls
    assert 'path("audit/", include("kit_audit.urls")),' in urls
    assert '"kit_audit.middleware.AuditMiddleware",' in read(project, MW)
    assert "KIT_MIDDLEWARE: list[str] = [" in read(project, MW)


def test_apply_is_idempotent(adapter, project):
    adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    before = snapshot(project, APPS, URLS, MW)
    again = adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    assert not again.changed and not again.applied
    assert snapshot(project, APPS, URLS, MW) == before


def test_reapply_with_changed_wiring_replaces_only_own_block(adapter, project):
    adapter.apply_wiring(project, AUTH, wiring(django_apps=["kit_auth"]), dry_run=False)
    adapter.apply_wiring(project, AUDIT, wiring(django_apps=["kit_audit"]), dry_run=False)
    adapter.apply_wiring(project, AUDIT, wiring(django_apps=["kit_audit", "kit_audit_ui"]), dry_run=False)
    text = read(project, APPS)
    assert text.index("kit_auth") < text.index("kit_audit")  # urutan sisip dipertahankan
    assert '"kit_audit_ui"' in text and '"kit_auth"' in text
    adapter.apply_wiring(project, AUDIT, wiring(), dry_run=False)  # wiring kosong = cabut blok
    assert "kit_audit" not in read(project, APPS) and "kit_auth" in read(project, APPS)


def test_empty_wiring_creates_no_files(adapter, project):
    plan = adapter.apply_wiring(project, AUDIT, wiring(), dry_run=False)
    assert not plan.changed
    assert not (project / "config" / "kit_apps.py").exists()


def test_only_touched_registries_written(adapter, project):
    plan = adapter.apply_wiring(project, AUDIT, wiring(django_apps=["kit_audit"]), dry_run=False)
    assert plan.paths == (APPS,)
    assert not (project / URLS).exists() and not (project / MW).exists()


# --- revert --------------------------------------------------------------------------


def test_revert_removes_only_that_object(adapter, project):
    adapter.apply_wiring(
        project,
        AUTH,
        wiring(django_apps=["kit_auth"], url_includes=[{"prefix": "", "module": "kit_auth.urls"}]),
        dry_run=False,
    )
    adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    plan = adapter.revert_wiring(project, AUDIT, dry_run=False)
    assert plan.applied and set(plan.paths) == {APPS, URLS, MW}
    assert "kit_audit" not in read(project, APPS) + read(project, URLS) + read(project, MW)
    assert '"kit_auth"' in read(project, APPS)
    assert 'path("", include("kit_auth.urls")),' in read(project, URLS)


def test_revert_roundtrip_returns_to_empty_canonical(adapter, project):
    adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    adapter.revert_wiring(project, AUDIT, dry_run=False)
    assert read(project, APPS).endswith("KIT_INSTALLED_APPS: list[str] = [\n]\n")
    assert _parse(_REGISTRIES[0], read(project, APPS)) == {}
    again = adapter.revert_wiring(project, AUDIT, dry_run=False)
    assert not again.changed  # idempoten


def test_revert_dry_run_and_missing_files(adapter, project):
    assert not adapter.revert_wiring(project, AUDIT).changed  # belum ada file registry
    adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    snap = snapshot(project, APPS, URLS, MW)
    plan = adapter.revert_wiring(project, AUDIT, dry_run=True)
    assert plan.changed and plan.dry_run
    assert snapshot(project, APPS, URLS, MW) == snap


# --- proteksi settings.py / urls.py -------------------------------------------------------


def test_settings_and_urls_never_touched(adapter, project):
    protected = ("config/settings.py", "config/urls.py", "manage.py", "pyproject.toml")
    snap = snapshot(project, *protected)
    adapter.adopt(project, dry_run=False)
    adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    adapter.apply_wiring(project, AUTH, wiring(django_apps=["kit_auth"]), dry_run=False)
    adapter.revert_wiring(project, AUDIT, dry_run=False)
    assert snapshot(project, *protected) == snap
    written = {p.relative_to(project).as_posix() for p in project.rglob("*") if p.is_file()}
    assert written == {*protected, "config/__init__.py", APPS, URLS, MW}  # tanpa file .tmp sisa


def test_symlinked_registry_escaping_root_is_refused(adapter, project, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("", encoding="utf-8")
    link = project / "config" / "kit_apps.py"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlink tidak didukung")
    with pytest.raises(AdapterError, match="keluar dari root"):
        adapter.apply_wiring(project, AUDIT, wiring(django_apps=["kit_audit"]), dry_run=False)
    assert outside.read_text(encoding="utf-8") == ""


# --- konflik, validasi, parser ketat -------------------------------------------------------


def test_conflicts_between_objects_rejected(adapter, project):
    adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    snap = snapshot(project, APPS, URLS, MW)
    for clash in (
        {"django_apps": ["kit_audit"]},
        {"url_includes": [{"prefix": "audit/", "module": "other.urls"}]},
        {"middleware": ["kit_audit.middleware.AuditMiddleware"]},
    ):
        with pytest.raises(AdapterError, match="sudah didaftarkan"):
            adapter.apply_wiring(project, AUTH, wiring(**clash), dry_run=False)
    assert snapshot(project, APPS, URLS, MW) == snap  # atomik: tidak ada penulisan parsial


def test_invalid_object_id_rejected(adapter, project):
    with pytest.raises(AdapterError):
        adapter.apply_wiring(project, "bad id", wiring(**AUDIT_W))
    with pytest.raises(AdapterError):
        adapter.revert_wiring(project, "@x/y\n# >>> z")


def test_validate_wiring(adapter):
    assert adapter.validate_wiring({"django_apps": ["a"]}).django_apps == ["a"]
    with pytest.raises(ValueError):
        adapter.validate_wiring({"django_apps": ["a; import os"]})


def test_apply_accepts_generic_basemodel(adapter, project):
    from pydantic import BaseModel

    class Other(BaseModel):
        django_apps: list[str] = ["kit_x"]

    plan = adapter.apply_wiring(project, AUDIT, Other(), dry_run=False)
    assert plan.paths == (APPS,)


@pytest.mark.parametrize(
    "content",
    [
        "KIT_INSTALLED_APPS = ['x']\n",  # literal inline tidak dikelola
        "import os\nKIT_INSTALLED_APPS: list[str] = [\n]\n",
        'KIT_INSTALLED_APPS: list[str] = [\n    "manual",\n]\n',  # entri di luar blok
        'KIT_INSTALLED_APPS: list[str] = [\n    # >>> radian-kit: @a/b\n    "x",\n]\n',  # blok tak ditutup
        "KIT_INSTALLED_APPS: list[str] = [\n    # >>> radian-kit: @a/b\n    # <<< radian-kit: @a/c\n]\n",
        "KIT_INSTALLED_APPS: list[str] = [\n]\nprint('nakal')\n",
        "kode_developer = 1\n",
    ],
)
def test_corrupt_or_foreign_registry_is_never_overwritten(adapter, project, content):
    (project / APPS).write_text(content, encoding="utf-8")
    with pytest.raises(AdapterError, match="dikelola radian-kit"):
        adapter.apply_wiring(project, AUDIT, wiring(django_apps=["kit_audit"]), dry_run=False)
    assert read(project, APPS) == content


@pytest.mark.parametrize(
    "content", ["", "\n\n", "KIT_INSTALLED_APPS: list[str] = []\n", "# komentar\nKIT_INSTALLED_APPS = []\n"]
)
def test_empty_template_registries_are_accepted(adapter, project, content):
    (project / APPS).write_text(content, encoding="utf-8")
    adapter.apply_wiring(project, AUDIT, wiring(django_apps=["kit_audit"]), dry_run=False)
    assert '"kit_audit"' in read(project, APPS)


def test_urls_template_empty_form_and_crlf(adapter, project):
    (project / URLS).write_bytes(b"from django.urls import include, path\r\n\r\nKIT_URLPATTERNS: list = []\r\n")
    adapter.apply_wiring(project, AUDIT, wiring(url_includes=[{"prefix": "a/", "module": "m.urls"}]), dry_run=False)
    assert b"\r\n" not in (project / URLS).read_bytes()
    assert 'path("a/", include("m.urls")),' in read(project, URLS)


# --- paket -----------------------------------------------------------------------------------


def test_sync_packages_dry_run_plan(adapter):
    plan = adapter.sync_packages(["django-cotton>=2.0", "celery[redis]"], ["old-pkg"], dev=False)
    assert plan.dry_run and not plan.executed
    assert plan.commands == (("uv", "add", "django-cotton>=2.0", "celery[redis]"), ("uv", "remove", "old-pkg"))
    assert adapter.sync_packages(["pytest"], [], dev=True).commands == (("uv", "add", "--dev", "pytest"),)
    assert adapter.sync_packages([], []).commands == ()


@pytest.mark.parametrize("bad", ["--index-url=evil", "pkg; rm -rf /", "a b", "", "-e .", "pkg\nother", "$(x)"])
def test_sync_packages_rejects_unsafe_specs(adapter, bad):
    with pytest.raises(AdapterError, match="tidak valid"):
        adapter.sync_packages([bad], [])


def test_sync_packages_executes_through_runner(project):
    calls = []
    a = DjangoAdapter(project, runner=lambda cmd, cwd, t: calls.append((cmd, cwd)) or (0, ""), run_checks=False)
    plan = a.sync_packages(["httpx"], ["requests"], dry_run=False)
    assert plan.executed and not plan.dry_run
    assert [c[0] for c in calls] == [["uv", "add", "httpx"], ["uv", "remove", "requests"]]
    assert all(c[1] == project for c in calls)


def test_sync_packages_failure_and_missing_root(project):
    failing = DjangoAdapter(project, runner=lambda *a: (1, "boom"))
    with pytest.raises(AdapterError, match=r"gagal.*boom"):
        failing.sync_packages(["httpx"], [], dry_run=False)
    with pytest.raises(AdapterError, match="project_root"):
        DjangoAdapter().sync_packages(["httpx"], [], dry_run=False)


# --- adopt ---------------------------------------------------------------------------------------


def test_adopt_dry_run_then_apply(adapter, project):
    plan = adapter.adopt(project)
    assert plan.files.dry_run and set(plan.files.paths) == {APPS, URLS, MW}
    assert not (project / APPS).exists()
    hooks = {h.path: h for h in plan.hooks}
    assert set(hooks) == {"config/settings.py", "config/urls.py"}
    assert "INSTALLED_APPS += KIT_INSTALLED_APPS" in hooks["config/settings.py"].lines
    assert not any(h.present for h in plan.hooks)
    applied = adapter.adopt(project, dry_run=False)
    assert applied.files.applied and (project / MW).exists()
    assert not adapter.adopt(project, dry_run=False).files.changed  # idempoten


def test_adopt_detects_existing_hooks_and_keeps_existing_registry(adapter, project):
    (project / "config" / "settings.py").write_text(
        'ROOT_URLCONF = "config.urls"\n'
        "from config.kit_apps import KIT_INSTALLED_APPS\n"
        "from config.kit_middleware import KIT_MIDDLEWARE\n",
        encoding="utf-8",
    )
    (project / APPS).write_text("KIT_INSTALLED_APPS: list[str] = []\n", encoding="utf-8")
    plan = adapter.adopt(project)
    assert set(plan.files.paths) == {URLS, MW}  # registry yang sudah ada tidak diganti
    assert next(h for h in plan.hooks if h.path == "config/settings.py").present


def test_adopt_rejects_non_django_and_corrupt_registry(adapter, tmp_path, project):
    with pytest.raises(AdapterError, match="Bukan proyek Django"):
        adapter.adopt(tmp_path)
    (project / APPS).write_text("sesuatu = 1\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="dikelola radian-kit"):
        adapter.adopt(project)


def test_adopt_settings_package_layout(adapter, project):
    (project / "manage.py").write_text(
        'os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")\n', encoding="utf-8"
    )
    (project / "config" / "settings.py").unlink()
    (project / "config" / "settings").mkdir()
    (project / "config" / "settings" / "base.py").write_text('ROOT_URLCONF = "config.urls"\n', encoding="utf-8")
    hooks = adapter.adopt(project).hooks
    assert hooks[0].path == "config/settings/base.py" and hooks[1].path == "config/urls.py"


def test_adopt_unresolvable_settings(adapter, project):
    (project / "manage.py").write_text("print('tanpa settings module')\n", encoding="utf-8")
    hooks = adapter.adopt(project).hooks
    assert [h.path for h in hooks] == [None, None]


# --- doctor -----------------------------------------------------------------------------------------


def by_name(results):
    return {r.name: r for r in results}


def test_doctor_reports_without_running_commands(adapter, project):
    r = by_name(adapter.doctor(project))
    assert r["deteksi"].status == "ok" and "pytest" not in r
    assert r[f"registry:{APPS}"].status == "warn"
    assert r["pengait:config/settings.py"].status == "warn"
    adapter.adopt(project, dry_run=False)
    adapter.apply_wiring(project, AUDIT, wiring(**AUDIT_W), dry_run=False)
    r = by_name(adapter.doctor(project))
    assert r[f"registry:{APPS}"].status == "ok" and "1 objek" in r[f"registry:{APPS}"].message


def test_doctor_flags_corrupt_registry_and_non_django(adapter, project, tmp_path):
    (project / MW).write_text("kode = 1\n", encoding="utf-8")
    assert by_name(adapter.doctor(project))[f"registry:{MW}"].status == "fail"
    (r,) = adapter.doctor(tmp_path)
    assert r.status == "fail" and not r.ok


def test_doctor_runs_manage_check_and_pytest(project):
    seen = []

    def runner(cmd, cwd, timeout):
        seen.append(cmd)
        return (0, "ok") if cmd[2] == "python" else (5, "no tests")

    r = by_name(DjangoAdapter(project, runner=runner).doctor(project))
    assert ["uv", "run", "python", "manage.py", "check"] in seen and ["uv", "run", "pytest", "-q"] in seen
    assert r["manage.py check"].status == "ok"
    assert r["pytest"].status == "warn"  # exit 5 = tidak ada tes


def test_doctor_failing_commands(project):
    r = by_name(DjangoAdapter(project, runner=lambda *a: (1, "SystemCheckError")).doctor(project))
    assert r["manage.py check"].status == "fail" and "SystemCheckError" in r["manage.py check"].message
    assert r["pytest"].status == "fail"


def test_default_runner_handles_missing_binary_and_runs_real_command(tmp_path):
    from radian_kit.adapters.django import _run

    assert _run(["perintah-tidak-ada-xyz"], tmp_path, 5)[0] == 127
    import sys

    code, out = _run([sys.executable, "-c", "print('halo')"], tmp_path, 30)
    assert (code, out) == (0, "halo")
    code, _ = _run([sys.executable, "-c", "import time; time.sleep(5)"], tmp_path, 1)
    assert code == 124
