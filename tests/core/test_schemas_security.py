from __future__ import annotations

import pytest
from pydantic import ValidationError

from radian_kit.core.schemas import (
    CopyFileRule,
    EnvVarContract,
    KitObjectManifest,
    LockedFileEntry,
    _validate_safe_rel_path,
)

UNSAFE_PATHS = [
    "../etc/passwd",
    "a/../../b",
    "a/b/..",
    "..\\windows\\system32",
    "/etc/passwd",
    "\\\\server\\share",
    "C:\\Windows\\x",
    "c:/x",
    "~/secrets",
    "",
    "   ",
    "a\x00b",
]

SAFE_PATHS = [
    "templates/cotton/modal_form.html",
    "apps/{{ app_name }}/templates/x.html",
    "a\\b\\c.txt",
    "..hidden/file",
    "dir/..name",
]


@pytest.mark.parametrize("path", UNSAFE_PATHS)
def test_unsafe_paths_rejected(path):
    with pytest.raises(ValueError):
        _validate_safe_rel_path(path)


@pytest.mark.parametrize("path", SAFE_PATHS)
def test_safe_paths_accepted(path):
    assert _validate_safe_rel_path(path)


@pytest.mark.parametrize("path", UNSAFE_PATHS)
def test_copy_files_src_and_dest_reject_unsafe(path):
    with pytest.raises(ValidationError):
        CopyFileRule(src=path, dest="ok.txt")
    with pytest.raises(ValidationError):
        CopyFileRule(src="ok.txt", dest=path)


def test_manifest_copy_files_traversal_rejected(manifest_factory):
    data = manifest_factory()
    data["install"]["copy_files"] = [{"src": "a.txt", "dest": "../../outside.txt"}]
    with pytest.raises(ValidationError, match="traversal"):
        KitObjectManifest.model_validate(data)


def test_lockfile_entry_path_rejected():
    with pytest.raises(ValidationError):
        LockedFileEntry(path="../x", sha256="a" * 64)
    with pytest.raises(ValidationError):
        LockedFileEntry(path="ok.txt", sha256="XYZ")


SECRETS = [
    "-----BEGIN RSA PRIVATE KEY-----",
    "AKIAIOSFODNN7EXAMPLE",
    "sk-" + "a" * 32,
    "ghp_" + "A" * 36,
    "xoxb-1234567890-abcdef",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop",
]


@pytest.mark.parametrize("secret", SECRETS)
def test_env_contract_rejects_secret_in_example_and_description(secret):
    with pytest.raises(ValidationError, match="rahasia"):
        EnvVarContract(key="API_TOKEN", description="x", example=secret)
    with pytest.raises(ValidationError, match="rahasia"):
        EnvVarContract(key="API_TOKEN", description=f"pakai {secret}")


@pytest.mark.parametrize("secret", SECRETS)
def test_manifest_env_contract_secret_rejected(manifest_factory, secret):
    data = manifest_factory()
    data["install"]["env_contract"] = [{"key": "API_TOKEN", "description": "d", "example": secret}]
    with pytest.raises(ValidationError):
        KitObjectManifest.model_validate(data)


def test_env_contract_safe_example_ok():
    e = EnvVarContract(key="REDIS_URL", description="Broker", example="http://localhost:6379/0")
    assert e.required is True


@pytest.mark.parametrize("key", ["lower", "1ABC", "A", "HAS-DASH", "has space", ""])
def test_env_key_format_enforced(key):
    with pytest.raises(ValidationError):
        EnvVarContract(key=key, description="x")
