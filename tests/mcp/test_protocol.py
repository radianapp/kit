from __future__ import annotations

import io
import json

TOOLS = {"search_objects", "get_object_info", "plan_project", "apply_project", "verify_project", "get_design_md"}


def test_initialize_negotiates_protocol(env):
    r = env.rpc("initialize", {"protocolVersion": "2024-11-05"})["result"]
    assert (
        r["protocolVersion"] == "2024-11-05"
        and r["serverInfo"]["name"] == "radian-kit"
        and "tools" in r["capabilities"]
    )
    assert env.rpc("initialize", {"protocolVersion": "1999-01-01"})["result"]["protocolVersion"] == "2025-06-18"


def test_tools_list_exposes_exactly_six_tools_without_shell(env):
    tools = env.rpc("tools/list")["result"]["tools"]
    assert {t["name"] for t in tools} == TOOLS and len(tools) == 6
    assert not any("shell" in t["name"] or "exec" in t["name"] or "run" in t["name"] for t in tools)
    for t in tools:
        assert (
            t["inputSchema"]["type"] == "object"
            and t["inputSchema"]["additionalProperties"] is False
            and t["description"]
        )
    apply = next(t for t in tools if t["name"] == "apply_project")["inputSchema"]
    assert "plan_id" in apply["required"]


def test_ping_and_notifications(env):
    assert env.rpc("ping")["result"] == {}
    assert env.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_protocol_errors(env):
    s = env.server
    assert json.loads(s.handle_line("{rusak"))["error"]["code"] == -32700
    assert json.loads(s.handle_line("[]"))["error"]["code"] == -32600
    assert s.handle({"jsonrpc": "1.0", "id": 1, "method": "ping"})["error"]["code"] == -32600
    assert s.handle([1])["error"]["code"] == -32600
    assert env.rpc("tidak/ada")["error"]["code"] == -32601
    assert s.handle({"jsonrpc": "2.0", "id": True, "method": "ping"})["error"]["code"] == -32600
    assert s.handle({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": [1]})["error"]["code"] == -32602
    assert env.rpc("tools/call", {"arguments": {}})["error"]["code"] == -32602
    assert env.rpc("tools/call", {"name": "rm_rf"})["error"]["code"] == -32602
    assert json.loads(s.handle_line("x" * (5 * 1024 * 1024 + 1)))["error"]["code"] == -32600


def test_stdio_loop_roundtrip(env):
    inp = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        + "\n\n"
        + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        + "\n"
    )
    out = io.StringIO()
    env.server.serve(inp, out)
    lines = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [x["id"] for x in lines] == [1, 2]


def test_every_tool_reply_has_status_and_human_summary(made):
    calls = [
        ("search_objects", {"query": "audit"}),
        ("get_object_info", {"ref": "@official/modal-crud-htmx"}),
        ("plan_project", {"project_path": str(made.project), "add": ["@official/modal-crud-htmx"]}),
        ("verify_project", {"project_path": str(made.project)}),
        ("get_design_md", {"project_path": str(made.project)}),
        ("apply_project", {"project_path": str(made.project)}),
        ("get_object_info", {"ref": "@official/hantu"}),
    ]
    for name, args in calls:
        data, _ = made.tool(name, **args)
        assert (
            data["status"] in {"ok", "blocked", "error"}
            and isinstance(data["human_summary"], str)
            and data["human_summary"]
        )
