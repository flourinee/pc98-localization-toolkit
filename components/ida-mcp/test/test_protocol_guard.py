import asyncio
import json

import pytest

from ida_mcp import protocol_guard as guard


@pytest.mark.parametrize("method", [[], {}, ["initialize"], None, True, 1])
def test_invalid_method_types_are_left_to_the_protocol_parser(monkeypatch, method):
    monkeypatch.setattr(guard, "is_mcp_legacy_protocol_enabled", lambda: False)
    original = {"type": "http.request", "body": json.dumps({"method": method}).encode()}
    received = []

    async def app(scope, receive, send):
        received.append(await receive())

    async def receive():
        return original

    async def send(message):
        pytest.fail(f"Unexpected middleware response: {message}")

    asyncio.run(guard.LegacyProtocolGateMiddleware(app)(
        {"type": "http", "method": "POST", "headers": []}, receive, send,
    ))
    assert received == [original]
