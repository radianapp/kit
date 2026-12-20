"""``init`` di folder yang sudah berisi dokumen Blueprint (W-018): dokumen dipertahankan, tidak pernah ditimpa."""

from __future__ import annotations

import tomllib

import pytest
from catalog_builder import FakeRunner, manifest, put_object

from radian_kit.adapters.django import DjangoAdapter
from radian_kit.core.installer import Installer, InstallError
from radian_kit.core.planner import PlanError, init_fingerprint, is_doc_file, plan_init
from radian_kit.core.verifier import verify_project
from radian_kit.core.workspaces import sync_workspace

MODAL = "@official/modal-crud-htmx"
BLUEPRINT = {
    "README.md": "# Nata - Blueprint\n",
    "DECISIONS.md": "D-01\n",
    "PROMPT.md": "prompt\n",
    "MANIFEST.txt": "abc README.md\n",
    "docs/02-PRD.md": "# PRD\n",
    ".git/HEAD": "ref: refs/heads/main\n",
}


def blueprint(root, extra=None):
    files = {**BLUEPRINT, **(extra or {})}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return files


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def plan(env, adapter=None, **kw):
    a = adapter or env["adapter"]()
    return a, plan_init(env["db"], env["project"], a, template="@official/django-web", name="Nata", **kw)


def with_template_gitignore(env):
    (env["ws_root"] / "django-web" / "template" / ".gitignore").write_text(".env\n.venv/\n", encoding="utf-8")
    assert sync_workspace(env["db"], "official").errors == []


@pytest.mark.parametrize(
    ("rel", "doc"),
    [
        ("README.md", True),
        ("docs/05-WIREFRAME.html", True),
        ("LICENSE", True),
        ("MANIFEST.txt", True),
        ("manage.py", False),
        ("pyproject.toml", False),
        ("config/settings.py", False),
    ],
)
def test_doc_file_classification(rel, doc):
    assert is_doc_file(rel) is doc


def test_blueprint_folder_keeps_documents_and_creates_project(env):
    root = env["project"]
    root.mkdir()
    files = blueprint(root)
    a, p = plan(env, add=[MODAL])
    assert p.ok and p.template.kept == ("README.md",)
    assert "README.md" not in p.files_to_add and "manage.py" in p.files_to_add
    assert p.to_dict()["files_kept"] == ["README.md"]
    assert "Dipertahankan" in p.human_summary and "README.md" in p.human_summary

    Installer(env["db"], a).apply(p)
    for rel, text in files.items():
        assert (root / rel).read_text(encoding="utf-8") == text, rel  # tidak ada yang ditimpa
    assert (root / "manage.py").is_file() and (root / "kit.yaml").is_file()
    lock = (root / "kit.lock.toml").read_text(encoding="utf-8")
    assert "README.md" not in lock and "DECISIONS.md" not in lock
    assert "templates/base.html" in {f["path"] for o in tomllib.loads(lock)["objects"] for f in o.get("files", [])}
    r = verify_project(root, a, db=env["db"], env={})
    assert r.health_status == "healthy", r.human_summary


def test_gitignore_is_merged_not_replaced(env):
    with_template_gitignore(env)
    root = env["project"]
    root.mkdir()
    blueprint(root, {".gitignore": "node_modules/\n.env\n"})
    a, p = plan(env)
    assert p.ok and p.template.merged == (".gitignore",)
    Installer(env["db"], a).apply(p)
    text = (root / ".gitignore").read_text(encoding="utf-8")
    assert text.startswith("node_modules/\n.env\n") and ".venv/" in text and text.count(".env\n") == 1


def test_clash_with_code_or_config_is_refused(env):
    root = env["project"]
    root.mkdir()
    blueprint(root, {"manage.py": "# punya saya\n"})
    with pytest.raises(PlanError, match="adopsi belum didukung") as exc:
        plan(env)
    assert "manage.py" in str(exc.value)
    assert (root / "manage.py").read_text(encoding="utf-8") == "# punya saya\n"


def test_existing_radian_kit_project_is_refused(env):
    root = env["project"]
    root.mkdir()
    (root / "kit.yaml").write_text("project: {}\n", encoding="utf-8")
    with pytest.raises(PlanError, match="sudah proyek radian-kit"):
        plan(env)


def test_component_file_clash_blocks_plan(env):
    root = env["project"]
    root.mkdir()
    blueprint(root, {"templates/base.html": "<p>milik saya</p>\n"})
    _, p = plan(env, add=[MODAL])
    assert not p.ok and any(c.kind == "file_exists" and "templates/base.html" in c.message for c in p.conflicts)


def test_folder_changed_after_planning_is_refused(env):
    root = env["project"]
    root.mkdir()
    blueprint(root)
    a, p = plan(env)
    (root / "docs/02-PRD.md").write_text("# PRD v2\n", encoding="utf-8")
    with pytest.raises(InstallError, match="berubah sejak rencana dibuat"):
        Installer(env["db"], a).apply(p)
    assert not (root / "manage.py").exists()


def test_failure_rollback_keeps_every_blueprint_file(env):
    with_template_gitignore(env)
    put_object(env["ws_root"], "needs-pkg", manifest("official", "needs-pkg", "package", {"packages": ["libz"]}))
    assert sync_workspace(env["db"], "official").errors == []
    root = env["project"]
    root.mkdir()
    (root / "empty-dir").mkdir()
    blueprint(root, {".gitignore": "node_modules/\n"})
    before = snapshot(root)
    failing = DjangoAdapter(root, runner=FakeRunner(1, "uv boom"), run_checks=False)
    _, p = plan(env, adapter=failing, add=[MODAL, "needs-pkg"])
    assert p.ok
    with pytest.raises(InstallError, match="uv boom"):
        Installer(env["db"], failing).apply(p)
    assert snapshot(root) == before  # README, docs, .git, .gitignore persis seperti semula
    assert (root / "empty-dir").is_dir()
    assert not (root / "config").exists() and not (root / "templates").exists()


def test_init_fingerprint():
    from pathlib import Path

    assert init_fingerprint(Path("tidak-ada-folder-ini")) == "init"
