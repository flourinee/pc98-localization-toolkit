from __future__ import annotations

from contextlib import nullcontext
import json
import sys
import types

import pytest
from fastmcp.exceptions import ToolError
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from ida_mcp import instance_registry as registry
from ida_mcp import registry_routes as routes


_POST_HANDLERS = {
    "/register": routes._register_handler,
    "/update_instance": routes._update_instance_handler,
    "/deregister": routes._deregister_handler,
    "/select_instance": routes._select_instance_handler,
    "/call": routes._call_handler,
    "/debug": routes._debug_post,
    "/shutdown": routes._shutdown_handler,
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(registry, "_instances", [])
    monkeypatch.setattr(registry, "_call_locks", {})
    monkeypatch.setattr(registry, "_current_instance_port", None)
    monkeypatch.setattr(registry, "_last_reap_ts", [0.0])
    monkeypatch.setattr(routes, "is_gateway_request_authorized", lambda request: True)
    monkeypatch.setattr(routes, "DEBUG_ENABLED", False)
    app = Starlette(routes=[
        Route(path, handler, methods=["POST"])
        for path, handler in _POST_HANDLERS.items()
    ])
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.mark.parametrize("path", _POST_HANDLERS)
@pytest.mark.parametrize("body", [b"{", b"[]", b"null", b"true", b'"text"'])
def test_post_rejects_invalid_json_objects(client, path, body):
    response = client.post(path, content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_json"
    assert registry._instances == []


@pytest.mark.parametrize("field, value", [("pid", True), ("port", True)])
def test_register_rejects_boolean_identifiers(client, field, value):
    payload = {"pid": 123, "port": 10000, field: value}

    response = client.post("/register", json=payload)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == f"invalid_{field}"
    assert registry._instances == []


@pytest.mark.parametrize("params", [[], [1], "text", False, 1])
def test_call_rejects_non_object_params_without_changing_health(client, params):
    client.post("/register", json={"pid": 123, "port": 10000})

    response = client.post("/call", json={"port": 10000, "tool": "get_metadata", "params": params})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_params"
    assert registry._instances[0]["health"] == "healthy"


def test_tool_error_does_not_disable_a_reachable_instance(client, monkeypatch):
    class FakeClient:
        def __init__(self, url, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def call_tool(self, tool, params):
            if tool == "missing_tool":
                raise ToolError("Unknown tool: missing_tool")
            return types.SimpleNamespace(content=[types.SimpleNamespace(text='{"ok":true}')])

    monkeypatch.setitem(sys.modules, "fastmcp", types.SimpleNamespace(Client=FakeClient))
    monkeypatch.setattr(routes.socket, "create_connection", lambda *args, **kwargs: nullcontext())
    client.post("/register", json={"pid": 123, "port": 10000})

    response = client.post("/call", json={"port": 10000, "tool": "missing_tool"})

    assert response.status_code == 400
    assert "missing_tool" in response.json()["error"]["message"]
    entry = registry._instances[0]
    assert entry["health"] == "healthy"
    assert entry["consecutive_failures"] == 0
    assert entry["quarantined_until"] == 0
    assert registry._auto_routable_instance(entry)
    assert not registry._call_locks[10000].locked()
    response = client.post("/call", json={"port": 10000, "tool": "get_metadata"})
    assert response.status_code == 200
    assert response.json()["data"] == {"ok": True}


@pytest.mark.parametrize("path", _POST_HANDLERS)
@pytest.mark.parametrize("body", [b"", b"\xff"])
def test_post_rejects_empty_or_invalid_encoded_json(client, path, body):
    response = client.post(path, content=body)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_json"


@pytest.mark.parametrize("path, field", [
    ("/update_instance", "pid"), ("/update_instance", "port"),
    ("/deregister", "pid"), ("/select_instance", "port"),
    ("/call", "pid"), ("/call", "port"),
])
def test_routes_reject_boolean_identifiers(client, path, field):
    client.post("/register", json={"pid": 1, "port": 1})
    response = client.post(path, json={field: True, "tool": "get_metadata"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == f"invalid_{field}"
    assert len(registry._instances) == 1
    assert registry._instances[0]["health"] == "healthy"


@pytest.mark.parametrize("path, field", [
    ("/shutdown", "force"), ("/select_instance", "clear"),
    ("/debug", "enable"), ("/debug", "enabled"),
])
def test_routes_reject_string_booleans(client, path, field, monkeypatch):
    shutdowns = []
    monkeypatch.setattr(routes.threading, "Timer", lambda *args: shutdowns.append(args))
    registry._current_instance_port = 10000

    response = client.post(path, json={field: "false"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == f"invalid_{field}"
    assert not shutdowns
    assert not routes.DEBUG_ENABLED
    assert registry._current_instance_port == 10000


@pytest.mark.parametrize("tool", [True, 123, ["get_metadata"], {"name": "get_metadata"}])
def test_call_rejects_non_string_tool_names(client, tool):
    response = client.post("/call", json={"pid": 123, "tool": tool})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_tool"


def test_real_mcp_tool_errors_preserve_instance_health(client, monkeypatch):
    import fastmcp

    backend = fastmcp.FastMCP("test-backend")
    real_client = fastmcp.Client

    @backend.tool
    def double(value: int) -> int:
        return value * 2

    monkeypatch.setattr(fastmcp, "Client", lambda url, timeout: real_client(backend))
    monkeypatch.setattr(routes.socket, "create_connection", lambda *args, **kwargs: nullcontext())
    client.post("/register", json={"pid": 123, "port": 10000})

    for tool, params in [("missing_tool", {}), ("double", {"value": "invalid"})]:
        response = client.post("/call", json={"port": 10000, "tool": tool, "params": params})
        assert response.status_code == 400
        assert registry._instances[0]["health"] == "healthy"
        assert registry._instances[0]["consecutive_failures"] == 0
        assert not registry._call_locks[10000].locked()

    response = client.post("/call", json={"port": 10000, "tool": "double", "params": {"value": 7}})
    assert response.status_code == 200
    assert response.json()["data"] == 14


@pytest.mark.parametrize("timeout", [float("inf"), float("-inf"), float("nan"), "bad", []])
def test_invalid_timeout_falls_back_to_configured_default(client, monkeypatch, timeout):
    observed = []

    class FakeClient:
        def __init__(self, url, timeout):
            observed.append(timeout)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def call_tool(self, tool, params):
            return types.SimpleNamespace(content=[types.SimpleNamespace(text='{"ok":true}')])

    monkeypatch.setitem(sys.modules, "fastmcp", types.SimpleNamespace(Client=FakeClient))
    monkeypatch.setattr(routes.socket, "create_connection", lambda *args, **kwargs: nullcontext())
    client.post("/register", json={"pid": 123, "port": 10000})
    response = client.post("/call", content=json.dumps({
        "port": 10000, "tool": "get_metadata", "timeout": timeout,
    }))

    assert response.status_code == 200
    assert observed == [routes.REQUEST_TIMEOUT]
