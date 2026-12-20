# ruff: noqa: F811
from __future__ import annotations

import json

from test_cli_project import cli  # noqa: F401


def test_ai_defaults_off_and_add_use_remove(cli):
    assert "nonaktif" in cli("ai", "list").output
    cli("ai", "add", "lokal", "-k", "ollama", "-m", "llama3")
    cli("ai", "add", "oa", "-k", "byok", "-m", "gpt", "--base-url", "https://api.example.com/v1", "--key-env", "OA_KEY")
    state = json.loads(cli("ai", "list", "--json").output)
    assert state["active"] == "lokal" and {p["id"] for p in state["profiles"]} == {"lokal", "oa"}
    cli("ai", "use", "oa")
    assert json.loads(cli("ai", "list", "--json").output)["active"] == "oa"
    cli("ai", "use", "off")
    assert json.loads(cli("ai", "list", "--json").output)["active"] is None
    cli("ai", "remove", "oa")
    assert [p["id"] for p in json.loads(cli("ai", "list", "--json").output)["profiles"]] == ["lokal"]


def test_ai_rejects_insecure_and_never_takes_a_key(cli):
    cli("ai", "add", "x", "-k", "byok", "-m", "m", "--base-url", "http://api.example.com", "--key-env", "K", expect=1)
    cli(
        "ai",
        "add",
        "x",
        "-k",
        "byok",
        "-m",
        "m",
        "--base-url",
        "https://a.example.com",
        "--key-env",
        "bad key",
        expect=1,
    )
    cli("ai", "use", "tidak-ada", expect=1)
    cli("ai", "test", "tidak-ada", expect=1)
