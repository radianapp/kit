from __future__ import annotations

import os

import pytest
import yaml

from radian_kit.core import object_files as of
from radian_kit.core.db import StateDB


def _mk_local(client):
    """Tambah workspace lokal + satu objek ui-copy lewat API."""
    root = client.tmp / "mine"
    root.mkdir()
    s, _ = client.post("/api/workspaces", {"source": str(root), "namespace": "local", "trust": "local"})
    assert s == 200
    s, d = client.post("/api/objects/new", {"slug": "kartu-ku", "type": "ui-copy", "workspace": "local"})
    assert s == 200 and d["ref"] == "@local/kartu-ku@0.1.0"
    return root, d["ref"]


def test_tree_and_read_official_is_readonly(client):
    s, d = client.get("/api/catalog/object/tree?ref=@official/modal-crud-htmx")
    assert s == 200 and d["editable"] is False and any(f["path"] == "kit-object.yaml" for f in d["files"])
    s, f = client.get("/api/catalog/object/file?ref=@official/modal-crud-htmx&path=kit-object.yaml")
    assert s == 200 and "modal-crud-htmx" in f["content"] and f["language"] == "yaml"
    s, e = client.post(
        "/api/catalog/object/file", {"ref": "@official/modal-crud-htmx", "path": "kit-object.yaml", "content": "x"}
    )
    assert s == 409 and "Salin" in e["error"]["message"]


@pytest.mark.parametrize("bad", ["../x.txt", "/etc/passwd", "C:/x", "a/../../x", ".git/config"])
def test_path_confinement(client, bad):
    _, ref = _mk_local(client)
    s, _ = client.post("/api/catalog/object/file", {"ref": ref, "path": bad, "content": "x"})
    assert s == 409
    s, _ = client.get(f"/api/catalog/object/file?ref={ref}&path={bad}")
    assert s == 409


def test_edit_local_saves_and_syncs(client):
    root, ref = _mk_local(client)
    s, d = client.post(
        "/api/catalog/object/file", {"ref": ref, "path": "files/example.html", "content": "<h1>Halo</h1>\n"}
    )
    assert s == 200 and d["synced"]
    assert (root / "kartu-ku" / "files" / "example.html").read_text() == "<h1>Halo</h1>\n"
    # berkas baru di subfolder
    s, _ = client.post("/api/catalog/object/file", {"ref": ref, "path": "files/baru/x.css", "content": "a{}"})
    assert s == 200
    # ubah ringkasan manifest -> katalog ikut berubah
    _, f = client.get(f"/api/catalog/object/file?ref={ref}&path=kit-object.yaml")
    data = yaml.safe_load(f["content"])
    data["meta"]["summary"] = "Ringkasan baru yang jelas."
    s, _ = client.post(
        "/api/catalog/object/file",
        {"ref": ref, "path": "kit-object.yaml", "content": yaml.safe_dump(data, allow_unicode=True)},
    )
    assert s == 200
    _, d = client.get(f"/api/catalog/object?ref={ref}")
    assert d["summary"] == "Ringkasan baru yang jelas." and d["editable"] is True


def test_manifest_validation_blocks_bad_save(client):
    root, ref = _mk_local(client)
    before = (root / "kartu-ku" / "kit-object.yaml").read_text()
    s, e = client.post("/api/catalog/object/file", {"ref": ref, "path": "kit-object.yaml", "content": "a: [1"})
    assert s == 409 and "tidak valid" in e["error"]["message"]
    _, f = client.get(f"/api/catalog/object/file?ref={ref}&path=kit-object.yaml")
    data = yaml.safe_load(f["content"])
    data["slug"] = "lain-lagi"
    s, e = client.post(
        "/api/catalog/object/file", {"ref": ref, "path": "kit-object.yaml", "content": yaml.safe_dump(data)}
    )
    assert s == 409 and "slug" in e["error"]["message"]
    assert (root / "kartu-ku" / "kit-object.yaml").read_text() == before


def test_size_and_binary_limits(client):
    root, ref = _mk_local(client)
    big = "a" * (of.MAX_FILE_BYTES + 1)
    s, _ = client.post("/api/catalog/object/file", {"ref": ref, "path": "files/big.txt", "content": big})
    assert s == 409
    (root / "kartu-ku" / "files" / "b.bin").write_bytes(b"\x00\x01\x02")
    s, e = client.get(f"/api/catalog/object/file?ref={ref}&path=files/b.bin")
    assert s == 409 and "biner" in e["error"]["message"]


def test_symlink_ignored_and_rejected(client):
    root, ref = _mk_local(client)
    outside = client.tmp / "rahasia.txt"
    outside.write_text("rahasia")
    link = root / "kartu-ku" / "files" / "tautan.txt"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlink tidak tersedia")
    _, t = client.get(f"/api/catalog/object/tree?ref={ref}")
    assert all(f["path"] != "files/tautan.txt" for f in t["files"])
    s, _ = client.get(f"/api/catalog/object/file?ref={ref}&path=files/tautan.txt")
    assert s == 409
    s, _ = client.post("/api/catalog/object/file", {"ref": ref, "path": "files/tautan.txt", "content": "x"})
    assert s == 409 and outside.read_text() == "rahasia"


def test_fork_official_to_local(client):
    s, e = client.post("/api/catalog/object/fork", {"ref": "@official/modal-crud-htmx"})
    assert s == 409 and "workspace lokal" in e["error"]["message"]
    _mk_local(client)
    s, d = client.post("/api/catalog/object/fork", {"ref": "@official/modal-crud-htmx"})
    assert s == 200 and d["ref"].startswith("@local/modal-crud-htmx") and d["errors"] == []
    s, d2 = client.post("/api/catalog/object/fork", {"ref": "@official/modal-crud-htmx"})
    assert s == 200 and d2["ref"].startswith("@local/modal-crud-htmx-2")
    s, info = client.get(f"/api/catalog/object?ref={d['ref']}")
    assert info["editable"] is True and info["title"].endswith("(salinan)")
    s, e = client.post("/api/catalog/object/fork", {"ref": "@official/modal-crud-htmx", "slug": "modal-crud-htmx"})
    assert s == 409


def test_create_object_validates(client):
    _mk_local(client)
    s, _ = client.post("/api/objects/new", {"slug": "Bad Slug", "type": "ui-copy"})
    assert s == 409
    s, _ = client.post("/api/objects/new", {"slug": "okok", "type": "aneh"})
    assert s == 400
    with StateDB(client.db_path) as db:
        assert db.get_workspace("local") is not None
