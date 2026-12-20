from __future__ import annotations

import copy
import tomllib

import pytest
from pydantic import ValidationError

from radian_kit.core.schemas import (
    ProjectLockfile,
    dump_lockfile,
    load_lockfile,
    migrate_lockfile_v1_0_to_v1_1,
)


@pytest.fixture
def v10(lock_v10_toml):
    return tomllib.loads(lock_v10_toml)


def test_migrator_sets_version_stack_and_snapshot(v10):
    out = migrate_lockfile_v1_0_to_v1_1(v10)
    assert out["schema_version"] == "1.1"
    assert out["stack"] == "django"
    audit, modal = out["objects"]
    assert audit["wiring_snapshot"] == {
        "django_apps": ["kit_audit"],
        "url_includes": [{"prefix": "audit/", "module": "kit_audit.urls"}],
        "middleware": [],
    }
    assert modal["wiring_snapshot"] == {}
    for obj in out["objects"]:
        assert "wiring_apps" not in obj
        assert "wiring_urls" not in obj


def test_migrator_does_not_mutate_input_and_is_deterministic(v10):
    snapshot = copy.deepcopy(v10)
    first = migrate_lockfile_v1_0_to_v1_1(v10)
    assert v10 == snapshot
    assert migrate_lockfile_v1_0_to_v1_1(v10) == first


def test_migrator_idempotent_on_v11(v10):
    once = migrate_lockfile_v1_0_to_v1_1(v10)
    assert migrate_lockfile_v1_0_to_v1_1(once) == once


def test_migrator_rejects_unknown_version(v10):
    v10["schema_version"] = "9.9"
    with pytest.raises(ValueError, match="tidak dikenal"):
        migrate_lockfile_v1_0_to_v1_1(v10)


def test_migrator_rejects_malformed_wiring_urls(v10):
    v10["objects"][0]["wiring_urls"] = ["tanpa-pemisah"]
    with pytest.raises(ValueError, match="prefix:module"):
        migrate_lockfile_v1_0_to_v1_1(v10)


def test_load_lockfile_v10_yields_v11_model(lock_v10_toml):
    lock = load_lockfile(lock_v10_toml)
    assert lock.schema_version == "1.1"
    assert lock.stack == "django"
    assert lock.objects[0].wiring_snapshot["django_apps"] == ["kit_audit"]
    assert lock.objects[1].files[0].path == "templates/cotton/modal_form.html"


def test_dump_then_load_roundtrip(lock_v10_toml):
    lock = load_lockfile(lock_v10_toml)
    text = dump_lockfile(lock)
    assert 'schema_version = "1.1"' in text
    again = load_lockfile(text)
    assert again == lock
    assert dump_lockfile(again) == text


def test_load_lockfile_from_path(tmp_path, lock_v10_toml):
    f = tmp_path / "kit.lock.toml"
    f.write_text(lock_v10_toml, encoding="utf-8")
    assert len(load_lockfile(f).objects) == 2


def test_load_lockfile_invalid_toml():
    with pytest.raises(ValueError, match="TOML"):
        load_lockfile("schema_version = ")


def test_lockfile_rejects_bad_sha_and_path(v10):
    v10["objects"][0]["manifest_sha256"] = "zz"
    with pytest.raises(ValidationError):
        ProjectLockfile.model_validate(v10)


def test_lockfile_rejects_traversal_file_after_migration(v10):
    v10["objects"][1]["files"][0]["path"] = "../../x"
    with pytest.raises(ValidationError):
        ProjectLockfile.model_validate(v10)


def test_lockfile_unknown_version_rejected(v10):
    v10["schema_version"] = "2.0"
    with pytest.raises(ValidationError):
        ProjectLockfile.model_validate(v10)
