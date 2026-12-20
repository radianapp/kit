"""Nama proyek ``--name`` mengalir ke template dan komponen (W-022)."""

from __future__ import annotations

from radian_kit.core.installer import Installer
from radian_kit.core.planner import plan_init
from radian_kit.core.workspaces import sync_workspace

BRANDED = "@official/branded"


def init(env, **kw):
    kw.setdefault("template", "@official/django-web")
    kw.setdefault("name", "Toko Kita")
    return plan_init(env["db"], env["project"], env["adapter"](), **kw)


def add_branded(add_object):
    add_object(
        "branded",
        "ui-copy",
        {"copy_files": [{"src": "files/t.html", "dest": "templates/t.html"}]},
        files={"files/t.html": "<title>[[ brand_name ]]</title>\n"},
        parameters=[{"name": "brand_name", "label": "Merek", "type": "string", "default": "Aplikasi Saya"}],
    )


def test_name_becomes_copier_project_name(env):
    plan = init(env)
    assert plan.ok and plan.template.answers == {"project_name": "Toko Kita"}
    Installer(env["db"], env["adapter"]()).apply(plan, actor="cli")
    assert (env["project"] / "README.md").read_text(encoding="utf-8") == "# Toko Kita\n"


def test_explicit_project_name_answer_wins(env):
    plan = init(env, answers={"project_name": "Nama Lain"})
    assert plan.template.answers == {"project_name": "Nama Lain"}


def test_template_without_project_name_question_gets_no_extra_answer(env):
    tpl = env["ws_root"] / "django-web" / "template" / "copier.yml"
    tpl.write_text("database:\n  type: str\n  default: sqlite\n", encoding="utf-8")
    assert sync_workspace(env["db"], "official").errors == []
    plan = init(env)
    assert plan.ok and plan.template.answers == {}


def test_name_is_default_brand_name(env, add_object):
    add_branded(add_object)
    plan = init(env, add=[BRANDED])
    assert plan.ok, plan.human_summary
    obj = next(o for o in plan.adds if o.ref.startswith(BRANDED))
    assert obj.params["brand_name"] == "Toko Kita"
    assert not any("brand_name" in w for w in plan.warnings)


def test_explicit_brand_name_param_wins(env, add_object):
    add_branded(add_object)
    plan = init(env, add=[BRANDED], params={"brand_name": "Merek Saya"})
    obj = next(o for o in plan.adds if o.ref.startswith(BRANDED))
    assert obj.params["brand_name"] == "Merek Saya"


def test_brand_default_not_reported_as_unknown_param_without_branded_object(env):
    plan = init(env, add=["@official/modal-crud-htmx"])
    assert plan.ok and not any("brand_name" in w for w in plan.warnings)
