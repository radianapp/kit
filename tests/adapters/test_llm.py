from __future__ import annotations

import json

import pytest

from radian_kit.adapters import llm


def cfg(**kw):
    return llm.LLMConfig(**{"provider": "ollama", "model": "m", **kw})


def test_default_is_off_and_refuses_politely():
    c = llm.load_config({})
    assert c.provider == "off"
    with pytest.raises(llm.LLMDisabled):
        llm.get_client(c).complete("halo")


@pytest.mark.parametrize(
    "env",
    [
        {"RADIAN_KIT_LLM_PROVIDER": "gpt"},
        {"RADIAN_KIT_LLM_TIMEOUT": "abc"},
        {"RADIAN_KIT_LLM_TIMEOUT": "0"},
        {"RADIAN_KIT_LLM_TIMEOUT": "9999"},
    ],
)
def test_load_config_rejects_bad_values(env):
    with pytest.raises(llm.LLMError):
        llm.load_config(env)


def test_load_config_reads_env():
    c = llm.load_config(
        {"RADIAN_KIT_LLM_PROVIDER": " Ollama ", "RADIAN_KIT_LLM_MODEL": "qwen", "RADIAN_KIT_LLM_TIMEOUT": "5"}
    )
    assert (c.provider, c.model, c.timeout) == ("ollama", "qwen", 5.0)


def test_ollama_request_and_response():
    seen = {}

    def transport(url, headers, body, timeout):
        seen.update(url=url, body=json.loads(body), timeout=timeout)
        return json.dumps({"response": "jawaban"}).encode()

    client = llm.get_client(cfg(timeout=7), transport=transport)
    assert client.complete("tanya", system="sistem") == "jawaban"
    assert seen["url"] == "http://127.0.0.1:11434/api/generate" and seen["timeout"] == 7
    assert seen["body"] == {"model": "m", "prompt": "tanya", "stream": False, "system": "sistem"}


@pytest.mark.parametrize("url", ["http://example.com:11434", "ftp://127.0.0.1", "http://u:p@127.0.0.1", "bukan-url"])
def test_ollama_only_loopback(url):
    with pytest.raises(llm.LLMError):
        llm.get_client(cfg(base_url=url))


def test_ollama_requires_model_and_valid_reply():
    with pytest.raises(llm.LLMError, match="MODEL"):
        llm.get_client(llm.LLMConfig(provider="ollama"))
    for raw in (b"bukan json", b"[1]", b'{"x":1}'):
        with pytest.raises(llm.LLMError):
            llm.get_client(cfg(), transport=lambda *a, raw=raw: raw).complete("x")


def byok(**kw):
    return llm.LLMConfig(
        provider="byok", model="gpt-x", base_url="https://api.example.com/v1/", api_key_env="MY_KEY", **kw
    )


def test_byok_sends_bearer_from_env_and_never_stores_key():
    seen = {}

    def transport(url, headers, body, timeout):
        seen.update(url=url, headers=headers, body=json.loads(body))
        return json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()

    c = llm.get_client(byok(), env={"MY_KEY": "rahasia"}, transport=transport)
    assert c.complete("p") == "ok"
    assert seen["url"] == "https://api.example.com/v1/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer rahasia"
    assert seen["body"]["messages"] == [{"role": "user", "content": "p"}]
    assert "rahasia" not in repr(byok())


def test_byok_validation():
    with pytest.raises(llm.LLMError, match="memerlukan"):
        llm.get_client(llm.LLMConfig(provider="byok", model="m"))
    with pytest.raises(llm.LLMError, match="kosong"):
        llm.get_client(byok(), env={})
    with pytest.raises(llm.LLMError, match="https"):
        llm.get_client(
            llm.LLMConfig(provider="byok", model="m", base_url="http://api.example.com", api_key_env="K"),
            env={"K": "x"},
        )
    loop = llm.LLMConfig(provider="byok", model="m", base_url="http://localhost:8000/v1", api_key_env="K")
    assert (
        llm.get_client(
            loop, env={"K": "x"}, transport=lambda *a: b'{"choices":[{"message":{"content":"z"}}]}'
        ).complete("p")
        == "z"
    )
    for raw in (b'{"choices":[]}', b'{"choices":[{"message":{"content":5}}]}'):
        with pytest.raises(llm.LLMError, match="teks"):
            llm.get_client(byok(), env={"MY_KEY": "x"}, transport=lambda *a, raw=raw: raw).complete("p")


def test_http_post_maps_network_errors(monkeypatch):
    import urllib.error

    def boom(*a, **k):
        raise urllib.error.URLError("ditolak")

    monkeypatch.setattr(llm.urllib.request, "urlopen", boom)
    with pytest.raises(llm.LLMError, match="tidak dapat dihubungi"):
        llm._http_post("http://127.0.0.1:1", {}, b"{}", 1)

    def http500(*a, **k):
        raise urllib.error.HTTPError("u", 500, "x", {}, None)

    monkeypatch.setattr(llm.urllib.request, "urlopen", http500)
    with pytest.raises(llm.LLMError, match="HTTP 500"):
        llm._http_post("http://127.0.0.1:1", {}, b"{}", 1)


def test_http_post_success_and_size_limit(monkeypatch):
    import io

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda *a, **k: Resp(b'{"a":1}'))
    assert llm._http_post("http://127.0.0.1:1", {}, b"{}", 1) == b'{"a":1}'
    monkeypatch.setattr(llm, "MAX_RESPONSE", 3)
    with pytest.raises(llm.LLMError, match="terlalu besar"):
        llm._http_post("http://127.0.0.1:1", {}, b"{}", 1)


def test_core_never_imports_llm_adapter():
    import pathlib

    core = pathlib.Path(llm.__file__).parents[1] / "core"
    assert not any("adapters.llm" in p.read_text(encoding="utf-8") for p in core.glob("*.py"))


def test_http_sends_radian_kit_user_agent(monkeypatch):
    """CDN seperti Cloudflare memblokir User-Agent 'Python-urllib' (HTTP 403)."""
    import urllib.request

    from radian_kit.adapters import llm

    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            return b"{}"

    def fake_open(req, timeout):
        seen["ua"], seen["method"] = req.get_header("User-agent"), req.get_method()
        return Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    llm._http_post("https://api.example.com/v1/models", {}, None, 5)
    assert seen["ua"].startswith("radian-kit/") and seen["method"] == "GET"
