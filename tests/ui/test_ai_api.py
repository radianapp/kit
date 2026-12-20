from __future__ import annotations

import json

import pytest

SECRET = "sk-super-rahasia-123456"


class FakeNet:
    """Transport LLM palsu: merekam semua panggilan; tidak pernah menyentuh jaringan."""

    def __init__(self):
        self.calls: list[tuple[str, dict, dict]] = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, json.loads(body) if body is not None else None))
        if url.endswith("/v1/models"):
            return json.dumps({"data": [{"id": "gemma4"}, {"id": "gpt-x"}]}).encode()
        if url.endswith("/models"):
            from radian_kit.adapters.llm import LLMError

            raise LLMError("LLM menjawab HTTP 404.")
        if url.endswith("/api/tags"):
            return json.dumps({"models": [{"name": "llama3.2"}]}).encode()
        if "/chat/completions" in url:
            return json.dumps({"choices": [{"message": {"content": "OK dari byok"}}]}).encode()
        return json.dumps({"response": "OK dari ollama"}).encode()


@pytest.fixture
def net(board):
    fake = FakeNet()
    board.server.service.ai.transport = fake
    board.login()
    return fake


def _byok(client, **kw):
    body = {
        "id": "openai",
        "name": "OpenAI",
        "kind": "byok",
        "model": "gpt-x",
        "base_url": "https://api.example.com/v1",
        "api_key_env": "MY_TEST_KEY",
        **kw,
    }
    return client.post("/api/ai/profiles", body)


def test_default_off_and_no_network(board, net):
    s, d = board.get("/api/ai")
    assert s == 200 and d["active"] is None and d["profiles"] == []
    s, e = board.post("/api/ai/analyze", {"ref": "@official/modal-crud-htmx"})
    assert s == 409 and e["error"]["code"] == "ai_off" and net.calls == []


def test_profile_crud_and_active(board, net):
    s, d = _byok(board)
    assert s == 200 and d["active"] == "openai" and d["profiles"][0]["key_ready"] is False
    s, d = board.post("/api/ai/profiles", {"id": "lokal", "name": "Ollama", "kind": "ollama", "model": "llama3"})
    assert s == 200 and d["active"] == "openai" and {p["id"] for p in d["profiles"]} == {"openai", "lokal"}
    s, d = board.post("/api/ai/active", {"id": "lokal"})
    assert d["active"] == "lokal"
    s, d = board.post("/api/ai/active", {"id": None})
    assert d["active"] is None
    s, d = board.post("/api/ai/profiles/lokal/delete", {})
    assert [p["id"] for p in d["profiles"]] == ["openai"]


@pytest.mark.parametrize(
    "bad",
    [
        {"base_url": "http://api.example.com/v1"},  # BYOK wajib https
        {"api_key_env": "bukan valid!"},
        {"model": ""},
        {"id": "Bad Id"},
        {"base_url": "https://user:pw@api.example.com"},
    ],
)
def test_profile_validation(board, net, bad):
    s, _ = _byok(board, **bad)
    assert s == 409


def test_ollama_must_be_loopback(board, net):
    s, _ = board.post(
        "/api/ai/profiles",
        {"id": "x", "name": "x", "kind": "ollama", "model": "m", "base_url": "http://10.0.0.5:11434"},
    )
    assert s == 409


def test_key_never_in_responses_or_disk(board, net, monkeypatch):
    monkeypatch.delenv("MY_TEST_KEY", raising=False)
    s, d = _byok(board, api_key=SECRET)
    assert s == 200 and d["profiles"][0]["key_status"] == "API Key tersimpan"
    assert SECRET not in json.dumps(d)
    s, t = board.post("/api/ai/test", {"id": "openai"})
    assert s == 200 and t["ok"] and t["reply"] == "OK dari byok"
    assert net.calls[-1][1]["Authorization"] == f"Bearer {SECRET}"  # hanya dikirim ke penyedia
    for f in board.tmp.rglob("*"):
        if f.is_file() and f.suffix in {".json", ".db", ".yaml", ".toml"}:
            assert SECRET.encode() not in f.read_bytes(), f  # DPAPI/base64: tidak pernah teks polos


def test_error_message_redacts_key(board, net, monkeypatch):
    monkeypatch.setenv("MY_TEST_KEY", SECRET)

    def boom(url, headers, body, timeout):
        from radian_kit.adapters.llm import LLMError

        raise LLMError(f"gagal dengan {SECRET}")

    board.server.service.ai.transport = boom
    _byok(board)
    s, e = board.post("/api/ai/test", {"id": "openai"})
    assert s == 502 and SECRET not in json.dumps(e) and "***" in e["error"]["message"]


def test_missing_key_is_clear_error(board, net, monkeypatch):
    monkeypatch.delenv("MY_TEST_KEY", raising=False)
    _byok(board)
    s, e = board.post("/api/ai/test", {"id": "openai"})
    assert s == 409 and "API Key belum diisi" in e["error"]["message"] and net.calls == []


def test_paste_key_without_env_name(board, net, monkeypatch):
    s, d = board.post(
        "/api/ai/profiles",
        {"id": "oa2", "name": "OA", "kind": "byok", "model": "m",
         "base_url": "https://api.example.com/v1", "api_key": SECRET},
    )
    assert s == 200 and d["profiles"][0]["key_ready"] is True
    s, _ = board.post("/api/ai/test", {"id": "oa2"})
    assert s == 200 and net.calls[-1][1]["Authorization"] == f"Bearer {SECRET}"
    s, d = board.post("/api/ai/profiles/oa2/delete", {})
    assert s == 200
    assert all("oa2" not in f.read_text() for f in board.tmp.rglob("ai-keys.json"))


def test_analyze_preview_requires_consent_for_remote(board, net, monkeypatch):
    monkeypatch.setenv("MY_TEST_KEY", SECRET)
    _byok(board)
    s, p = board.post("/api/ai/analyze", {"ref": "@official/modal-crud-htmx", "preview": True, "include_files": True})
    assert s == 200 and p["host"] == "api.example.com" and p["local"] is False and net.calls == []
    paths = [f["path"] for f in p["files"]]
    assert paths[0] == "kit-object.yaml" and "files/modal.html" in paths and "modal-crud-htmx" in p["prompt"]
    s, e = board.post("/api/ai/analyze", {"ref": "@official/modal-crud-htmx"})
    assert s == 403 and e["error"]["code"] == "consent_required" and net.calls == []
    s, a = board.post("/api/ai/analyze", {"ref": "@official/modal-crud-htmx", "consent": True})
    assert s == 200 and a["answer"] == "OK dari byok" and len(net.calls) == 1
    assert [f["path"] for f in a["files"]] == ["kit-object.yaml"]  # tanpa isi berkas bila tidak diminta


def test_analyze_local_ollama_needs_no_consent(board, net):
    board.post("/api/ai/profiles", {"id": "lokal", "name": "Ollama", "kind": "ollama", "model": "llama3"})
    s, a = board.post("/api/ai/analyze", {"ref": "@official/modal-crud-htmx"})
    assert s == 200 and a["answer"] == "OK dari ollama" and a["local"] is True
    assert net.calls[0][0].startswith("http://127.0.0.1:11434/")


def test_analyze_skips_secret_named_files(board, net, monkeypatch):
    monkeypatch.setenv("MY_TEST_KEY", SECRET)
    board.post("/api/ai/profiles", {"id": "lokal", "name": "O", "kind": "ollama", "model": "m"})
    root = board.tmp / "mine"
    root.mkdir()
    board.post("/api/workspaces", {"source": str(root), "namespace": "local", "trust": "local"})
    _, d = board.post("/api/objects/new", {"slug": "kartu-ku", "type": "ui-copy", "workspace": "local"})
    (root / "kartu-ku" / "files" / ".env").write_text("KUNCI=rahasia")
    (root / "kartu-ku" / "files" / "app.key").write_text("PRIVATE")
    s, p = board.post("/api/ai/analyze", {"ref": d["ref"], "preview": True, "include_files": True})
    assert s == 200 and all(".env" not in f["path"] and ".key" not in f["path"] for f in p["files"])
    assert "rahasia" not in p["prompt"] and "PRIVATE" not in p["prompt"]


def test_mcp_info_and_test(board, net):
    s, d = board.get("/api/mcp")
    assert s == 200 and len(d["tools"]) == 6 and {c["id"] for c in d["clients"]} >= {"claude-code", "cursor"}
    assert "mcpServers" in d["config"] and d["clients"][0]["text"].startswith("claude mcp add radian-kit")
    s, t = board.post("/api/mcp/test", {})
    assert s == 200 and t["ok"] and "plan_project" in t["tools"] and len(t["tools"]) == 6


def test_probe_lists_models_and_suggests_v1(board, net):
    body = {"kind": "byok", "base_url": "https://llm.example.com", "api_key": SECRET}
    s, r = board.post("/api/ai/probe", body)
    assert s == 200 and r["models"] == ["gemma4", "gpt-x"] and r["base_url"] == "https://llm.example.com/v1"
    assert r["base_url_changed"] is True and SECRET not in json.dumps(r)
    assert net.calls[-1][1]["Authorization"] == f"Bearer {SECRET}" and net.calls[-1][2] is None  # GET


def test_probe_uses_stored_key_and_requires_one(board, net):
    s, _ = board.post("/api/ai/probe", {"kind": "byok", "base_url": "https://api.example.com/v1"})
    assert s == 409 and net.calls == []
    _byok(board, api_key=SECRET, base_url="https://api.example.com/v1")
    s, r = board.post("/api/ai/probe", {"kind": "byok", "id": "openai", "base_url": "https://api.example.com/v1"})
    assert s == 200 and r["count"] == 2 and r["base_url_changed"] is False


def test_probe_ollama_lists_local_models(board, net):
    s, r = board.post("/api/ai/probe", {"kind": "ollama"})
    assert s == 200 and r["models"] == ["llama3.2"]
