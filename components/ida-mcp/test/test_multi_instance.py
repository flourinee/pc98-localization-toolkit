"""Deterministic routing races, independent of external IDA processes."""
import asyncio
from contextlib import nullcontext
import json
import threading
from types import SimpleNamespace
from urllib.parse import urlsplit

import fastmcp
import pytest

from ida_mcp import instance_registry as registry
from ida_mcp import registry_routes as routes


async def request(handler, payload):
    async def body():
        return payload

    return await handler(SimpleNamespace(json=body))


def record(pid, port, **fields):
    return registry._with_gateway_metadata({
        "pid": pid, "port": port, "ready": True, "lifecycle_state": "ready",
        "input_file": f"sample-{pid}.exe", "idb": f"sample-{pid}.i64",
        "last_seen_at": registry._now(), **fields,
    })


@pytest.fixture
def backends(monkeypatch):
    monkeypatch.setattr(registry, "_instances", [record(1, 12000), record(2, 12001)])
    monkeypatch.setattr(registry, "_call_locks", {})
    monkeypatch.setattr(registry, "_current_instance_port", None)
    monkeypatch.setattr(registry, "_last_reap_ts", [0.0])
    monkeypatch.setattr(routes.socket, "create_connection", lambda *a, **kw: nullcontext())
    calls = []

    class Client:
        def __init__(self, url, timeout):
            self.port = urlsplit(url).port

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def call_tool(self, name, params):
            calls.append((self.port, name))
            pid = next(i["pid"] for i in registry._instances if i["port"] == self.port)
            return SimpleNamespace(content=[SimpleNamespace(text=json.dumps({"pid": pid}))])

    monkeypatch.setattr(fastmcp, "Client", Client)
    return calls


@pytest.mark.parametrize("handler", [routes._call_handler, routes._update_instance_handler])
def test_conflicting_pid_and_port_are_rejected(backends, handler):
    before = [dict(entry) for entry in registry._instances]
    response = asyncio.run(request(handler, {"pid": 1, "port": 12001, "tool": "get_metadata", "ready": False}))
    assert response.status_code == 409
    assert json.loads(response.body)["error"]["code"] == "instance_identity_mismatch"
    assert registry._instances == before
    assert backends == []


@pytest.mark.parametrize("change", ["removed", "replaced", "moved", "database_changed"])
def test_queued_request_does_not_follow_a_changed_target(backends, change):
    async def run():
        waiting = asyncio.Event()
        gate = asyncio.Lock()
        await gate.acquire()

        class ObservedLock:
            async def acquire(self):
                waiting.set()
                return await gate.acquire()

            def release(self):
                gate.release()

        registry._call_locks[12000] = ObservedLock()
        task = asyncio.create_task(request(routes._call_handler, {"port": 12000, "tool": "rename_function"}))
        await asyncio.wait_for(waiting.wait(), 2)
        if change == "removed":
            registry._instances.pop(0)
        elif change == "replaced":
            registry._instances[0] = record(3, 12000)
        elif change == "moved":
            registry._instances[0]["port"] = 12002
        else:
            registry._instances[0]["input_file"] = "different.exe"
        gate.release()
        response = await asyncio.wait_for(task, 2)
        assert response.status_code == 409
        assert json.loads(response.body)["error"]["code"] == "instance_changed"
        assert not gate.locked()
        assert backends == []

    asyncio.run(run())


def test_queued_request_rechecks_readiness(backends):
    async def run():
        class StateChangingLock:
            async def acquire(self):
                registry._instances[0]["ready"] = False
                registry._instances[0]["lifecycle_state"] = "analyzing"
                return True

            def release(self):
                self.released = True

        gate = StateChangingLock()
        registry._call_locks[12000] = gate
        response = await request(routes._call_handler, {"port": 12000, "tool": "get_metadata"})
        assert response.status_code == 503
        assert gate.released
        assert backends == []

    asyncio.run(run())


@pytest.mark.parametrize("fails", [False, True])
def test_inflight_result_does_not_change_replacement_health(backends, monkeypatch, fails):
    replacement = record(3, 12000, health="degraded", consecutive_failures=1)
    expected = dict(replacement)

    class ReplacingClient:
        def __init__(self, url, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def call_tool(self, name, params):
            registry._instances[0] = replacement
            if fails:
                raise TimeoutError("old instance timed out")
            return SimpleNamespace(content=[SimpleNamespace(text='{"pid":1}')])

    monkeypatch.setattr(fastmcp, "Client", ReplacingClient)
    asyncio.run(request(routes._call_handler, {"pid": 1, "port": 12000, "tool": "get_metadata"}))
    assert replacement == expected


def test_late_pending_registration_cannot_downgrade_ready_instance(backends):
    before = dict(registry._instances[0])
    response = asyncio.run(request(routes._register_handler, {
        "pid": 1, "port": 12000, "ready": False, "lifecycle_state": "starting", "input_file": "original.exe",
    }))
    assert response.status_code == 200
    assert registry._instances[0] == before


def test_ready_registration_replaces_stale_port_owner(backends):
    registry._current_instance_port = 12000
    response = asyncio.run(request(routes._register_handler, record(3, 12000)))
    assert response.status_code == 200
    assert [(entry["pid"], entry["port"]) for entry in registry._instances] == [(2, 12001), (3, 12000)]
    assert registry._current_instance_port is None


def test_pending_registration_cannot_claim_an_owned_port(backends):
    before = [dict(entry) for entry in registry._instances]
    response = asyncio.run(request(routes._register_handler, record(3, 12000, ready=False, lifecycle_state="starting")))
    assert response.status_code == 409
    assert registry._instances == before


@pytest.mark.parametrize("port", [12000, None])
def test_proxy_pins_the_resolved_pid(monkeypatch, port):
    from ida_mcp.proxy import _state

    posted = []
    monkeypatch.setattr(_state, "get_instances", lambda: [record(1, 12000)])
    monkeypatch.setattr(_state, "choose_port", lambda: 12000)
    monkeypatch.setattr(_state, "http_post", lambda path, body, **kw: posted.append(body) or {"data": {"ok": True}})
    assert _state.forward("get_metadata", port=port) == {"ok": True}
    assert posted == [{"tool": "get_metadata", "params": {}, "port": 12000, "pid": 1}]


def test_proxy_rejects_boolean_port(monkeypatch):
    from ida_mcp.proxy import _state

    assert _state.forward("get_metadata", port=True)["error"]["code"] == "invalid_port"


def test_slow_tcp_probe_does_not_block_another_instance(backends, monkeypatch):
    async def run():
        started = asyncio.Event()
        release = threading.Event()
        loop = asyncio.get_running_loop()

        def connect(address, **kwargs):
            if address[1] == 12000:
                loop.call_soon_threadsafe(started.set)
                release.wait(3)
                raise ConnectionRefusedError("isolated unavailable backend")
            return nullcontext()

        monkeypatch.setattr(routes.socket, "create_connection", connect)
        slow = asyncio.create_task(request(routes._call_handler, {"port": 12000, "tool": "get_metadata"}))
        try:
            await asyncio.wait_for(started.wait(), 5)
            healthy = await asyncio.wait_for(request(routes._call_handler, {"port": 12001, "tool": "get_metadata"}), 1)
            assert healthy.status_code == 200
            assert not slow.done()
        finally:
            release.set()
            await slow
        assert backends == [(12001, "get_metadata")]

    asyncio.run(run())


def test_same_instance_serializes_but_other_instance_remains_available(backends, monkeypatch):
    async def run():
        entered = asyncio.Event()
        release = asyncio.Event()
        calls = []

        class Client:
            def __init__(self, url, timeout):
                self.port = urlsplit(url).port

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def call_tool(self, name, params):
                calls.append((self.port, name))
                if name == "slow":
                    entered.set()
                    await release.wait()
                return SimpleNamespace(content=[SimpleNamespace(text='{"ok":true}')])

        monkeypatch.setattr(fastmcp, "Client", Client)
        slow = asyncio.create_task(request(routes._call_handler, {"port": 12000, "tool": "slow"}))
        await asyncio.wait_for(entered.wait(), 2)
        queued = asyncio.create_task(request(routes._call_handler, {"port": 12000, "tool": "queued"}))
        try:
            other = await asyncio.wait_for(request(routes._call_handler, {"port": 12001, "tool": "other"}), 2)
            assert other.status_code == 200
            assert (12000, "queued") not in calls
        finally:
            release.set()
            results = await asyncio.gather(slow, queued)
        assert all(result.status_code == 200 for result in results)
        assert calls == [(12000, "slow"), (12001, "other"), (12000, "queued")]
        assert all(not lock.locked() for lock in registry._call_locks.values())

    asyncio.run(run())


def test_slow_reaping_allows_other_calls_and_preserves_fresh_heartbeat(backends, monkeypatch):
    async def run():
        started = asyncio.Event()
        release = threading.Event()
        loop = asyncio.get_running_loop()
        registry._instances[0]["last_seen_at"] = registry._now() - 60

        def probe(port):
            assert port == 12000
            loop.call_soon_threadsafe(started.set)
            release.wait(3)
            return False

        monkeypatch.setattr(registry, "_probe_port_alive", probe)
        listing = asyncio.create_task(routes._instances_handler(None))
        try:
            await asyncio.wait_for(started.wait(), 5)
            healthy = await asyncio.wait_for(request(routes._call_handler, {"port": 12001, "tool": "get_metadata"}), 1)
            assert healthy.status_code == 200
            assert not listing.done()
            heartbeat = await request(routes._update_instance_handler, {"pid": 1, "port": 12000, "ready": True})
            assert heartbeat.status_code == 200
        finally:
            release.set()
            response = await listing
        assert {entry["pid"] for entry in json.loads(response.body)} == {1, 2}

    asyncio.run(run())
