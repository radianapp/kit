from __future__ import annotations

import re

import yaml
from e2e_catalog import (
    FASTAPI_OBJECTS,
    FASTAPI_TEMPLATE,
    FLUTTER_OBJECTS,
    FLUTTER_TEMPLATE,
    OFFICIAL,
    TEMPLATES,
    UI_ONLY,
    WAVE1,
    WAVE2,
)

from radian_kit.core import design_md as dm
from radian_kit.core.schemas import load_kit_object, load_lockfile
from radian_kit.core.verifier import verify_project

CATEGORIES = {
    "Template Utama",
    "Fondasi UI & Layout",
    "Halaman Publik & Legal",
    "Komponen UI Interaktif",
    "Fitur Inti Backend",
    "Modul AI & Background",
    "Perintah Kerja & DevOps",
}
MARKER = re.compile(r"\[\[\s*([a-z][a-z0-9_]*)\s*\]\]")


def test_catalog_has_four_templates_and_nineteen_components(lab):
    assert lab.report.errors == [] and lab.report.added == 23
    rows = {r["slug"]: r["object_type"] for r in lab.db.find_kit_objects()}
    assert set(rows) == {
        *TEMPLATES,
        FASTAPI_TEMPLATE,
        FLUTTER_TEMPLATE,
        *WAVE1,
        *WAVE2,
        *FASTAPI_OBJECTS,
        *FLUTTER_OBJECTS,
    }
    assert {s for s, t in rows.items() if t == "template"} == {*TEMPLATES, FASTAPI_TEMPLATE, FLUTTER_TEMPLATE}


def test_every_manifest_follows_catalog_ux_rules():
    for folder in sorted(p for p in OFFICIAL.iterdir() if p.is_dir()):
        m = load_kit_object(folder / "kit-object.yaml")
        assert m.namespace == "official" and m.version == "1.0.0" and folder.name == m.slug
        assert m.meta.category in CATEGORIES, (m.slug, m.meta.category)
        assert m.usage.quick_start and m.usage.ai_hint, m.slug  # aturan UX (c) & (d) docs/14
        assert all(p.default is not None for p in m.parameters), f"{m.slug}: parameter tanpa default"
        declared = {p.name for p in m.parameters}
        for rule in m.install.copy_files:
            src = folder / rule.src
            assert src.is_file(), f"{m.slug}: {rule.src} tidak ada"
            used = set(MARKER.findall(src.read_text(encoding="utf-8")) + MARKER.findall(rule.dest))
            assert used <= declared, f"{m.slug}: marker [[ ]] tak dideklarasikan: {used - declared}"
        if m.type == "template":
            assert (folder / m.install.copier_source / "copier.yml").is_file()
            tpl = folder / m.install.copier_source
            registries = {
                "fastapi": ("app/kit_registry.py",),
                "flutter": ("lib/kit/kit_routes.dart", "lib/kit/kit_providers.dart"),
            }.get(
                m.compatibility.stack, tuple(f"config/{reg}.py" for reg in ("kit_apps", "kit_urls", "kit_middleware"))
            )
            for reg in registries:
                assert (tpl / reg).is_file(), f"{m.slug}: {reg} wajib (ADR-03)"
        if m.slug not in ("dasa-ui-base", *TEMPLATES) and m.type == "ui-copy" and m.compatibility.stack == "django":
            assert m.requires == ["@official/dasa-ui-base@>=1.0.0"], m.slug


def test_has_migrations_declared_only_for_model_packages():
    flags = {
        p.name: load_kit_object(p / "kit-object.yaml").install.has_migrations for p in OFFICIAL.iterdir() if p.is_dir()
    }
    assert (
        flags["auth-rbac"]
        and flags["audit-log"]
        and not any(v for k, v in flags.items() if k not in ("auth-rbac", "audit-log"))
    )


def test_dasa_ui_base_ships_design_md_tokens():
    m = load_kit_object(OFFICIAL / "dasa-ui-base" / "kit-object.yaml")
    assert m.design_md and m.design_md.path and m.design_md.tokens
    assert (OFFICIAL / "dasa-ui-base" / m.design_md.path).is_file()
    tokens = dm.normalize_tokens(m.design_md.tokens)
    assert tokens.colors and tokens.typography and tokens.spacing and tokens.do and tokens.dont


def test_all_components_install_on_both_templates_and_verify(lab):
    for template in TEMPLATES:
        root = lab.build(f"proj-{template}", template, add=WAVE1)
        report = verify_project(root, lab.adapter(root), db=lab.db)
        assert report.ok and report.health_status == "healthy", (template, report.human_summary)
        lock = load_lockfile(root / "kit.lock.toml")
        assert {o.slug for o in lock.objects} == set(WAVE1)
        assert lock.template.ref.startswith(f"@official/{template}@")
        apps = (root / "config" / "kit_apps.py").read_text(encoding="utf-8")
        urls = (root / "config" / "kit_urls.py").read_text(encoding="utf-8")
        mw = (root / "config" / "kit_middleware.py").read_text(encoding="utf-8")
        assert '"allauth"' in apps and '"auditlog"' in apps
        assert "apps.pages.urls" in urls and "allauth.urls" in urls
        assert "AuditlogMiddleware" in mw and "AccountMiddleware" in mw
        settings = (root / "config" / "settings" / "base.py").read_text(encoding="utf-8")
        assert "from config.kit_apps import KIT_INSTALLED_APPS" in settings  # settings utama tidak disentuh installer
        assert (root / "Justfile").is_file() and (root / "templates" / "base.html").is_file()


def test_template_answers_conditionally_render_docker_and_postgres(lab):
    plain = lab.build("plain", "django-web")
    assert not (plain / "Dockerfile").exists() and not (plain / "docker-compose.yml").exists()
    rich = lab.build("rich", "django-api", answers={"database": "postgresql", "use_docker": True})
    assert (rich / "Dockerfile").is_file() and "postgres" in (rich / "docker-compose.yml").read_text(encoding="utf-8")
    assert "psycopg" in (rich / "pyproject.toml").read_text(encoding="utf-8")


def test_web_docker_compose_supports_local_dev_and_web_container(lab):
    """W-022: db dibuka hanya di loopback untuk runserver lokal; web memakai host 'db' di jaringan Compose."""
    import yaml

    root = lab.build("dock", "django-web", answers={"database": "postgresql", "use_docker": True}, title="Toko Nata")
    compose = yaml.safe_load((root / "docker-compose.yml").read_text(encoding="utf-8"))
    assert compose["services"]["web"]["environment"] == {
        "DJANGO_SETTINGS_MODULE": "config.settings.production",  # menimpa nilai development dari .env
        "POSTGRES_HOST": "db",
        "POSTGRES_PORT": "5432",
    }
    assert compose["services"]["db"]["ports"] == ["127.0.0.1:${POSTGRES_PORT:-5432}:5432"]
    assert compose["services"]["db"]["environment"]["POSTGRES_DB"] == "toko-nata"
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# Toko Nata") and "docker compose up -d db" in readme
    assert "createdb -U postgres toko-nata" in readme  # createdb menerima nama bertanda hubung (SQL polos tidak)


def test_api_template_follows_stack_django_layout(lab):
    """W-025: django-api memakai .env.sample, settings per environment, apps core/accounts, dan /health/ publik."""
    root = lab.build("apialigned", "django-api")
    assert (root / ".env.sample").is_file() and not (root / ".env.example").exists()
    names = {f.name for f in (root / "config" / "settings").glob("*.py")}
    assert {"development.py", "staging.py", "production.py", "test.py"} <= names and not {"dev.py", "prod.py"} & names
    assert (root / "apps" / "core" / "models.py").is_file()
    assert (root / "apps" / "accounts" / "migrations" / "0001_initial.py").is_file()
    base = (root / "config" / "settings" / "base.py").read_text(encoding="utf-8")
    assert 'AUTH_USER_MODEL = "accounts.User"' in base and "os.environ" not in base
    assert "django>=6.1,<6.3" in (root / "pyproject.toml").read_text(encoding="utf-8")


def test_params_substituted_into_copied_files(lab):
    root = lab.build(
        "param",
        "django-web",
        add=("dasa-ui-base", "landing-legal-pages", "toast-notifications"),
        params={
            "brand_name": "Toko Maju",
            "contact_email": "legal@toko.id",
            "default_theme": "dark",
            "duration_ms": 2500,
        },
    )
    assert 'data-theme="dark"' in (root / "templates" / "base.html").read_text(encoding="utf-8")
    assert "Toko Maju" in (root / "templates" / "pages" / "landing.html").read_text(encoding="utf-8")
    assert "legal@toko.id" in (root / "templates" / "pages" / "terms.html").read_text(encoding="utf-8")
    assert "2500" in (root / "static" / "js" / "toast.js").read_text(encoding="utf-8")
    for p in root.rglob("*"):
        if p.is_file() and p.suffix in {".html", ".js", ".py", ".css"}:
            assert "[[" not in p.read_text(encoding="utf-8") or p.name == "base.py", f"marker tersisa di {p}"


def test_generated_design_md_is_valid_and_agents_md_references_it(lab):
    from radian_kit.core import agents_sync as ag

    root = lab.build("design", "django-web", add=UI_ONLY)
    res = dm.sync_project(lab.db, root)
    text = (root / "DESIGN.md").read_text(encoding="utf-8")
    assert dm.validate_design_md(text) == [] and "oklch(52% .19 262)" in text and "<c-dashboard.shell>" in text
    assert "@official/dasa-ui-base@1.0.0" in res.sources
    ag.sync_agents_md(root)
    agents = (root / "AGENTS.md").read_text(encoding="utf-8")
    assert res.sha256 in agents and "get_design_md" in agents


def test_remove_component_and_reverify(lab):
    root = lab.build("rm", "django-web", add=("dasa-ui-base", "auth-rbac", "audit-log"))
    lab.change(root, remove=["@official/audit-log"])
    report = verify_project(root, lab.adapter(root), db=lab.db)
    assert report.ok and "auditlog" not in (root / "config" / "kit_apps.py").read_text(encoding="utf-8")
    kit = yaml.safe_load((root / "kit.yaml").read_text(encoding="utf-8"))
    assert {o["ref"].split("@")[1] for o in kit["objects"]} == {"official/dasa-ui-base", "official/auth-rbac"}
