from __future__ import annotations

import pytest
from pydantic import ValidationError

from radian_kit.core.schemas import (
    DJANGO_REGISTRY,
    DjangoWiringSpec,
    KitObjectManifest,
    load_kit_object,
    load_recipe,
)


def test_valid_manifest_defaults(manifest_dict):
    m = KitObjectManifest.model_validate(manifest_dict)
    assert m.install.has_migrations is False
    assert m.install.hooks_policy == "forbidden"
    assert m.design_md is None
    assert m.install.wiring["django_apps"] == ["kit_audit"]


def test_has_migrations_true(manifest_factory):
    data = manifest_factory()
    data["install"]["has_migrations"] = True
    assert KitObjectManifest.model_validate(data).install.has_migrations is True


def test_has_migrations_must_be_bool(manifest_factory):
    data = manifest_factory()
    data["install"]["has_migrations"] = "maybe"
    with pytest.raises(ValidationError):
        KitObjectManifest.model_validate(data)


def test_design_md_with_path_and_tokens(manifest_factory):
    data = manifest_factory(design_md={"path": "DESIGN.md", "tokens": {"color": {"primary": "#123456"}}})
    m = KitObjectManifest.model_validate(data)
    assert m.design_md.path == "DESIGN.md"
    assert m.design_md.tokens["color"]["primary"] == "#123456"


def test_design_md_tokens_only(manifest_factory):
    m = KitObjectManifest.model_validate(manifest_factory(design_md={"tokens": {"spacing": 8}}))
    assert m.design_md.path is None


def test_design_md_empty_rejected(manifest_factory):
    with pytest.raises(ValidationError, match="path atau tokens"):
        KitObjectManifest.model_validate(manifest_factory(design_md={}))


@pytest.mark.parametrize("bad", ["../DESIGN.md", "/etc/DESIGN.md", "C:\\x\\DESIGN.md"])
def test_design_md_path_unsafe_rejected(manifest_factory, bad):
    with pytest.raises(ValidationError):
        KitObjectManifest.model_validate(manifest_factory(design_md={"path": bad}))


def test_v10_manifest_backward_compat(manifest_factory):
    data = manifest_factory(schema_version="1.0")
    data["compatibility"] = {"python": ">=3.12", "django": ">=5.2,<7.0", "stack_tags": ["htmx-2"]}
    data["install"]["uv_packages"] = ["django-cotton"]
    m = KitObjectManifest.model_validate(data)
    assert m.compatibility.stack == "django"
    assert m.compatibility.runtime == {"python": ">=3.12", "django": ">=5.2,<7.0"}
    assert m.install.packages == ["django-cotton"]


@pytest.mark.parametrize(
    ("field", "value"),
    [("slug", "Bad_Slug"), ("slug", "-x"), ("version", "1.0"), ("type", "plugin"), ("namespace", "Up")],
)
def test_invalid_scalar_fields(manifest_factory, field, value):
    with pytest.raises(ValidationError):
        KitObjectManifest.model_validate(manifest_factory(**{field: value}))


def test_template_requires_copier_source(manifest_factory):
    with pytest.raises(ValidationError, match="copier_source"):
        KitObjectManifest.model_validate(manifest_factory(type="template"))


def test_ui_copy_requires_copy_files(manifest_factory):
    data = manifest_factory()
    data["install"]["copy_files"] = []
    with pytest.raises(ValidationError, match="copy_files"):
        KitObjectManifest.model_validate(data)


def test_choice_parameter_requires_choices(manifest_factory):
    data = manifest_factory(parameters=[{"name": "mode", "label": "Mode", "type": "choice"}])
    with pytest.raises(ValidationError, match="choices"):
        KitObjectManifest.model_validate(data)


# --- Kontrak Django selaras isolated registry --------------------------------


def test_django_registry_contract():
    assert DJANGO_REGISTRY == {
        "django_apps": ("config/kit_apps.py", "KIT_INSTALLED_APPS"),
        "url_includes": ("config/kit_urls.py", "KIT_URLPATTERNS"),
        "middleware": ("config/kit_middleware.py", "KIT_MIDDLEWARE"),
    }
    assert set(DJANGO_REGISTRY) == set(DjangoWiringSpec.model_fields)


@pytest.mark.parametrize(
    "wiring",
    [
        {"django_apps": ['kit"; import os #']},
        {"django_apps": ["has space"]},
        {"django_apps": ["a", "a"]},
        {"middleware": ["__import__('os').system('x')"]},
        {"url_includes": [{"prefix": "/abs/", "module": "m.urls"}]},
        {"url_includes": [{"prefix": "../x/", "module": "m.urls"}]},
        {"url_includes": [{"prefix": 'a"/', "module": "m.urls"}]},
        {"url_includes": [{"prefix": "ok/", "module": "m.urls; x"}]},
        {"url_includes": [{"prefix": "a/", "module": "m.urls"}, {"prefix": "a/", "module": "n.urls"}]},
    ],
)
def test_django_wiring_rejects_injection_and_duplicates(manifest_factory, wiring):
    data = manifest_factory()
    data["install"]["wiring"] = wiring
    with pytest.raises(ValidationError):
        KitObjectManifest.model_validate(data)


def test_non_django_stack_wiring_validated(manifest_factory):
    data = manifest_factory()
    data["compatibility"] = {"stack": "fastapi", "runtime": {"python": ">=3.12"}}
    data["install"]["wiring"] = {"routers": [{"module": "app.kit.audit.router"}]}
    assert KitObjectManifest.model_validate(data).install.wiring["routers"][0]["symbol"] == "router"


# --- Loader YAML ---------------------------------------------------------------


def test_load_kit_object_from_yaml_text_and_path(tmp_path):
    text = """
schema_version: "1.1"
namespace: local
slug: just-commands
version: 0.1.0
type: command
meta: {title: Just, summary: Kumpulan perintah just standar., category: Tooling, author: Me}
install: {packages: []}
usage: {quick_start: Jalankan just.}
design_md: {tokens: {a: 1}}
"""
    assert load_kit_object(text).slug == "just-commands"
    f = tmp_path / "kit-object.yaml"
    f.write_text(text, encoding="utf-8")
    assert load_kit_object(f).design_md.tokens == {"a": 1}


@pytest.mark.parametrize("bad", ["- a\n- b", "just a string", ":\n  - [", ""])
def test_load_yaml_rejects_non_mapping_or_broken(bad):
    with pytest.raises(ValueError):
        load_kit_object(bad)


def test_load_recipe_v10_django_version_migrates():
    text = """
schema_version: "1.0"
project: {name: Portal Inventaris, slug: portal-inventaris, django_version: "6.0", preset: internal-app}
template: {ref: "@official/django-web@1.0.0", answers: {use_celery: true}}
workspaces: [{namespace: official, trust_level: official}]
objects:
  - {ref: "@official/audit-log@1.2.0", params: {retention_days: 365}}
"""
    r = load_recipe(text)
    assert r.project.runtime_version == "6.0"
    assert r.project.stack == "django"
    assert r.objects[0].enabled is True


def test_load_recipe_invalid_ref_rejected():
    text = """
project: {name: Portal, slug: portal}
template: {ref: "official/django-web"}
"""
    with pytest.raises(ValidationError):
        load_recipe(text)
