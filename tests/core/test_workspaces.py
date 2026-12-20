from __future__ import annotations

import shutil
import subprocess

import pytest
import yaml

from radian_kit.core.db import StateDB
from radian_kit.core.schemas import load_kit_object
from radian_kit.core.workspaces import (
    CatalogError,
    WorkspaceError,
    add_workspace,
    discover_manifests,
    get_object,
    new_object,
    remove_workspace,
    search_objects,
    sync_workspace,
)


@pytest.fixture
def db(tmp_path):
    with StateDB(tmp_path / "home" / "state.db") as d:
        yield d


@pytest.fixture
def two_ws(db, tmp_path, make_object):
    local, official = tmp_path / "local-ws", tmp_path / "official-ws"
    local.mkdir()
    official.mkdir()
    make_object(local, "local", "auth", title="Auth Lokal")
    make_object(official, "official", "auth", title="Auth Resmi")
    make_object(official, "official", "audit-log", type_="package", title="Catatan Audit")
    add_workspace(db, str(local))
    add_workspace(db, str(official), namespace="official", trust_level="official")
    for ns in ("local", "official"):
        sync_workspace(db, ns)
    return local, official


# --- registrasi -------------------------------------------------------------------


def test_add_directory_defaults_to_local(db, tmp_path):
    row = add_workspace(db, str(tmp_path))
    assert (row["namespace"], row["trust_level"], row["source_type"]) == ("local", "local", "directory")


def test_add_git_defaults_to_community_namespace_from_url(db):
    row = add_workspace(db, "https://github.com/acme/Kit-Pack.git")
    assert (row["namespace"], row["trust_level"], row["source_type"]) == ("kit-pack", "community", "git")


@pytest.mark.parametrize(
    ("kwargs", "msg"),
    [
        ({"source": "/tidak/ada/sama/sekali"}, "tidak ditemukan"),
        ({"source": "--upload-pack=evil", "source_type": "git"}, "URL Git"),
        ({"source": "plain-text", "source_type": "git"}, "URL Git"),
        ({"source": ".", "namespace": "Bad NS"}, "Namespace"),
        ({"source": ".", "trust_level": "godmode"}, "trust_level"),
        ({"source": ".", "source_type": "ftp"}, "source_type"),
    ],
)
def test_add_workspace_rejects_bad_input(db, kwargs, msg):
    source = kwargs.pop("source")
    with pytest.raises(WorkspaceError, match=msg):
        add_workspace(db, source, **kwargs)


def test_duplicate_namespace_rejected(db, tmp_path):
    add_workspace(db, str(tmp_path))
    with pytest.raises(WorkspaceError, match="sudah terdaftar"):
        add_workspace(db, str(tmp_path))


def test_remove_workspace_drops_index(db, tmp_path, make_object):
    make_object(tmp_path, "local", "auth")
    add_workspace(db, str(tmp_path))
    sync_workspace(db, "local")
    remove_workspace(db, "local")
    assert search_objects(db) == []
    with pytest.raises(WorkspaceError):
        remove_workspace(db, "local")


# --- sinkronisasi -------------------------------------------------------------------


def test_sync_indexes_and_reports(db, tmp_path, make_object):
    make_object(tmp_path, "local", "auth")
    make_object(tmp_path / "grup", "local", "billing")  # folder bersarang
    add_workspace(db, str(tmp_path))
    r = sync_workspace(db, "local")
    assert (r.added, r.updated, r.unchanged, r.removed, r.errors) == (2, 0, 0, 0, [])
    assert db.get_workspace("local")["last_synced_at"]


def test_sync_is_idempotent_then_detects_update_and_removal(db, tmp_path, make_object):
    p = make_object(tmp_path, "local", "auth")
    make_object(tmp_path, "local", "gone")
    add_workspace(db, str(tmp_path))
    sync_workspace(db, "local")
    assert sync_workspace(db, "local").unchanged == 2
    make_object(tmp_path, "local", "auth", title="Judul Baru")
    shutil.rmtree(tmp_path / "gone")
    r = sync_workspace(db, "local")
    assert (r.updated, r.removed, r.unchanged) == (1, 1, 0)
    assert get_object(db, "auth").title == "Judul Baru"
    assert p.exists()


def test_invalid_manifests_are_skipped_with_errors(db, tmp_path, make_object):
    make_object(tmp_path, "local", "good")
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "kit-object.yaml").write_text("slug: x\n", encoding="utf-8")
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "kit-object.yaml").write_text(": [", encoding="utf-8")
    (tmp_path / "binary").mkdir()
    (tmp_path / "binary" / "kit-object.yaml").write_bytes(b"\xff\xfe\x00")
    add_workspace(db, str(tmp_path))
    r = sync_workspace(db, "local")
    assert r.indexed == 1
    assert sorted(p for p, _ in r.errors) == ["bad/kit-object.yaml", "binary/kit-object.yaml", "broken/kit-object.yaml"]


def test_manifest_cannot_claim_foreign_namespace(db, tmp_path, make_object):
    make_object(tmp_path, "official", "auth")  # menyamar sebagai @official dari workspace lokal
    add_workspace(db, str(tmp_path))
    r = sync_workspace(db, "local")
    assert r.indexed == 0
    assert "tidak sama" in r.errors[0][1]


def test_duplicate_slug_version_in_workspace_reported(db, tmp_path, make_object):
    make_object(tmp_path / "a", "local", "auth")
    make_object(tmp_path / "b", "local", "auth")
    add_workspace(db, str(tmp_path))
    r = sync_workspace(db, "local")
    assert r.indexed == 1
    assert "duplikat" in r.errors[0][1]


def test_discover_skips_hidden_dirs_and_does_not_descend_into_objects(tmp_path, make_object):
    make_object(tmp_path, "local", "outer")
    make_object(tmp_path / "outer" / "files", "local", "inner")
    make_object(tmp_path / ".git" / "x", "local", "hidden")
    make_object(tmp_path / "node_modules", "local", "dep")
    found = [p.parent.name for p in discover_manifests(tmp_path)]
    assert found == ["outer"]


def test_sync_missing_workspace_or_folder(db, tmp_path):
    with pytest.raises(WorkspaceError, match="tidak ditemukan"):
        sync_workspace(db, "nope")
    sub = tmp_path / "w"
    sub.mkdir()
    add_workspace(db, str(sub))
    sub.rmdir()
    with pytest.raises(WorkspaceError, match="hilang"):
        sync_workspace(db, "local")


@pytest.mark.skipif(shutil.which("git") is None, reason="git tidak tersedia")
def test_git_workspace_clone_then_pull(db, tmp_path, make_object):
    repo = tmp_path / "remote"
    repo.mkdir()
    make_object(repo, "community-x", "widget")

    def git(*a):
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=repo, check=True, capture_output=True
        )

    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "init")
    add_workspace(db, repo.as_uri(), namespace="community-x", source_type="git")
    assert sync_workspace(db, "community-x").added == 1
    assert (db.path.parent / "workspaces" / "community-x" / ".git").is_dir()
    make_object(repo, "community-x", "gadget")
    git("add", ".")
    git("commit", "-qm", "more")
    r = sync_workspace(db, "community-x")
    assert (r.added, r.unchanged) == (1, 1)


@pytest.mark.skipif(shutil.which("git") is None, reason="git tidak tersedia")
def test_git_clone_failure_is_workspace_error(db, tmp_path):
    add_workspace(db, (tmp_path / "nonexistent-repo").as_uri(), namespace="broken")
    with pytest.raises(WorkspaceError, match="git gagal"):
        sync_workspace(db, "broken")


# --- isolasi namespace & katalog ------------------------------------------------------


def test_same_slug_in_two_workspaces_does_not_collide(db, two_ws):
    auths = search_objects(db, "auth", all_versions=True)
    assert sorted((e.namespace, e.title) for e in auths if e.slug == "auth") == [
        ("local", "Auth Lokal"),
        ("official", "Auth Resmi"),
    ]
    rows = db.conn.execute("SELECT COUNT(*) FROM kit_objects WHERE slug='auth'").fetchone()[0]
    assert rows == 2


def test_trust_and_edit_labels(db, two_ws):
    by_ns = {e.namespace: e for e in search_objects(db, "auth")}
    assert by_ns["local"].trust_label == "Milik Saya"
    assert by_ns["official"].trust_label == "Resmi"
    assert by_ns["official"].edit_label == "Paket Terkelola"


def test_community_label_and_copy_owned(db, tmp_path, make_object):
    make_object(
        tmp_path, "community", "pretty-ui", type_="ui-copy", install={"copy_files": [{"src": "a", "dest": "b"}]}
    )
    add_workspace(db, str(tmp_path), namespace="community", trust_level="community")
    sync_workspace(db, "community")
    (e,) = search_objects(db)
    assert (e.trust_label, e.edit_label) == ("Komunitas", "Salin-Milik")


def test_search_filters(db, two_ws, make_object):
    assert {e.slug for e in search_objects(db, "AUDIT")} == {"audit-log"}  # case-insensitive
    assert {e.slug for e in search_objects(db, "htmx")} == {"auth", "audit-log"}  # tag
    assert [e.namespace for e in search_objects(db, "", workspace="@official", object_type="package")] == [
        "official",
        "official",
    ]
    assert search_objects(db, "auth resmi")[0].title == "Auth Resmi"  # semua kata harus cocok
    assert search_objects(db, "zzz") == []
    assert search_objects(db, "", stack="fastapi") == []
    assert len(search_objects(db, "", stack="django")) == 3
    assert search_objects(db, "", workspace="ghost") == []


def test_search_latest_version_only_by_default(db, tmp_path, make_object):
    for v in ("1.2.0", "1.10.0", "1.9.0", "2.0.0-rc.1"):
        make_object(tmp_path / v, "local", "auth", version=v)
    add_workspace(db, str(tmp_path))
    sync_workspace(db, "local")
    assert [e.version for e in search_objects(db)] == ["1.10.0"]
    assert [e.version for e in search_objects(db, all_versions=True)] == ["2.0.0-rc.1", "1.10.0", "1.9.0", "1.2.0"]
    assert get_object(db, "auth").version == "1.10.0"  # stabil mengalahkan pre-release
    assert get_object(db, "@local/auth@2.0.0-rc.1").version == "2.0.0-rc.1"
    assert get_object(db, "@local/auth@1.9.0").version == "1.9.0"


def test_get_object_resolution_and_errors(db, two_ws):
    assert get_object(db, "@official/auth").title == "Auth Resmi"
    assert get_object(db, "audit-log").namespace == "official"  # slug unik -> tidak ambigu
    with pytest.raises(CatalogError, match="beberapa workspace"):
        get_object(db, "auth")
    with pytest.raises(CatalogError, match="tidak ditemukan"):
        get_object(db, "@official/nope")
    with pytest.raises(CatalogError, match="tidak ditemukan"):
        get_object(db, "@official/auth@9.9.9")
    with pytest.raises(CatalogError, match="Format ref"):
        get_object(db, "Not A Ref!")


# --- new-object -------------------------------------------------------------------


@pytest.mark.parametrize("type_", ["template", "package", "ui-copy", "command", "utility"])
def test_new_object_scaffold_is_valid_and_indexable(db, tmp_path, type_):
    add_workspace(db, str(tmp_path))
    path = new_object(db, "my-thing", object_type=type_, title="Barang Saya")
    manifest = load_kit_object(path)
    assert (manifest.namespace, manifest.slug, manifest.type, manifest.version) == ("local", "my-thing", type_, "0.1.0")
    assert manifest.meta.title == "Barang Saya"
    assert sync_workspace(db, "local").errors == []
    assert get_object(db, "@local/my-thing").type == type_


def test_new_object_template_has_registry_files(db, tmp_path):
    add_workspace(db, str(tmp_path))
    new_object(db, "base-x", object_type="template")
    cfg = tmp_path / "base-x" / "template" / "config"
    assert "KIT_INSTALLED_APPS" in (cfg / "kit_apps.py").read_text()
    assert "KIT_URLPATTERNS" in (cfg / "kit_urls.py").read_text()
    assert "KIT_MIDDLEWARE" in (cfg / "kit_middleware.py").read_text()
    assert (tmp_path / "base-x" / "template" / "copier.yml").exists()
    assert (
        yaml.safe_load((tmp_path / "base-x" / "kit-object.yaml").read_text())["install"]["copier_source"]
        == "./template"
    )


def test_new_object_errors(db, tmp_path):
    with pytest.raises(WorkspaceError, match="belum terdaftar"):
        new_object(db, "abc")
    add_workspace(db, str(tmp_path))
    for bad in ("A", "ab", "Bad_Slug", "../escape", "-x-"):
        with pytest.raises(WorkspaceError, match="Slug"):
            new_object(db, bad)
    new_object(db, "dup-obj")
    with pytest.raises(WorkspaceError, match="tidak ditimpa"):
        new_object(db, "dup-obj")
    add_workspace(db, "https://example.com/r.git", namespace="remote")
    with pytest.raises(WorkspaceError, match="git"):
        new_object(db, "xyz", workspace="remote")
