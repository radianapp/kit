"""W-033: Template @official/fastapi-api + objek contoh lewat FastApiAdapter (Copier nyata; FastAPI nyata bila ada)."""

from __future__ import annotations

import subprocess
import sys

import pytest
import yaml
from e2e_catalog import FASTAPI_OBJECTS, FASTAPI_TEMPLATE
from test_real_django import have

from radian_kit.adapters.base import get_adapter
from radian_kit.core import agents_sync as ag
from radian_kit.core.schemas import load_lockfile
from radian_kit.core.validator import validate_object
from radian_kit.core.verifier import verify_project


def build(lab, name="fa", add=()):
    return lab.build(name, FASTAPI_TEMPLATE, add=add, stack="fastapi", title="Toko Nata")


def test_fastapi_template_init_has_registry_loader_and_stack(lab):
    root = build(lab)
    kit = yaml.safe_load((root / "kit.yaml").read_text(encoding="utf-8"))
    assert kit["project"]["stack"] == "fastapi" and kit["project"]["runtime_version"] == "0.115"
    assert (root / "app" / "kit_registry.py").read_text(encoding="utf-8").count("= []") == 3
    for rel in ("app/main.py", "app/kit_loader.py", "app/config.py", ".env.sample", "tests/test_smoke.py"):
        assert (root / rel).is_file(), rel
    assert "Toko Nata" in (root / "README.md").read_text(encoding="utf-8")
    assert verify_project(root, lab.adapter(root), db=lab.db).ok
    assert get_adapter("fastapi", project_root=root).detect(root).matched


def test_fastapi_objects_install_verify_and_remove_cleanly(lab):
    root = build(lab, "fa-both", add=FASTAPI_OBJECTS)
    report = verify_project(root, lab.adapter(root), db=lab.db)
    assert report.ok and report.health_status == "healthy", report.human_summary
    lock = load_lockfile(root / "kit.lock.toml")
    assert {o.slug for o in lock.objects} == set(FASTAPI_OBJECTS)
    registry = (root / "app" / "kit_registry.py").read_text(encoding="utf-8")
    assert "app.kit.items.router" in registry and "RequestIdMiddleware" in registry and "init_items" in registry
    lab.change(root, remove=[f"@official/{s}" for s in FASTAPI_OBJECTS])
    assert verify_project(root, lab.adapter(root), db=lab.db).ok
    assert (root / "app" / "kit_registry.py").read_text(encoding="utf-8").count("= []") == 3


def test_django_object_is_rejected_on_fastapi_project(lab):
    from radian_kit.core.planner import plan_change

    root = build(lab, "fa-mismatch")
    plan = plan_change(lab.db, root, lab.adapter(root), add=["@official/audit-log"])
    assert not plan.ok and "stack" in plan.human_summary.lower()


def test_agents_md_block_is_stack_specific(lab):
    root = build(lab, "fa-agents")
    ag.sync_agents_md(root)
    text = (root / "AGENTS.md").read_text(encoding="utf-8")
    assert "app/kit_registry.py" in text and "kit_apps.py" not in text and "manage.py" not in text


@pytest.mark.parametrize("slug", [FASTAPI_TEMPLATE, *FASTAPI_OBJECTS])
def test_fastapi_objects_pass_kit_validate(lab, slug):
    report = validate_object(lab.db, f"@official/{slug}")
    assert report.ok, report.human_summary


RUN = """
from fastapi.testclient import TestClient
from app.main import create_app

with TestClient(create_app()) as c:
    assert c.get('/health').json() == {'status': 'ok'}
    r = c.get('/health')
    assert len(r.headers['x-request-id']) == 32
    assert c.get('/health', headers={'X-Request-ID': 'abc-12345678'}).headers['x-request-id'] == 'abc-12345678'
    assert c.get('/health', headers={'X-Request-ID': 'bad id!'}).headers['x-request-id'] != 'bad id!'
    assert c.get('/api/v1/items').json() == []
    made = c.post('/api/v1/items', json={'name': 'Kopi', 'price': 15000})
    assert made.status_code == 201
    item_id = made.json()['id']
    assert c.get(f'/api/v1/items/{item_id}').json()['name'] == 'Kopi'
    assert c.post('/api/v1/items', json={'name': '', 'price': -1}).status_code == 422
    assert c.delete(f'/api/v1/items/{item_id}').status_code == 204
    assert c.get(f'/api/v1/items/{item_id}').status_code == 404
    assert '/api/v1/items' in c.get('/openapi.json').json()['paths']
print('FASTAPI-OK')
"""


@pytest.mark.skipif(not have("fastapi", "httpx", "pydantic_settings"), reason="FastAPI tidak terpasang")
def test_real_fastapi_project_serves_health_and_example_components(lab):
    root = build(lab, "fa-real", add=FASTAPI_OBJECTS)
    res = subprocess.run([sys.executable, "-c", RUN], cwd=root, capture_output=True, text=True, timeout=180)
    assert "FASTAPI-OK" in res.stdout, res.stdout + res.stderr


@pytest.mark.skipif(not have("fastapi", "httpx", "pydantic_settings", "pytest"), reason="FastAPI tidak terpasang")
def test_real_fastapi_template_own_tests_pass(lab):
    root = build(lab, "fa-own")
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-cov", "-o", "addopts="],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert out.returncode == 0, out.stdout + out.stderr
