from __future__ import annotations

from unittest.mock import Mock

import pytest

from ida_mcp import instance_registry as registry


@pytest.fixture
def isolated_registry(monkeypatch):
    monkeypatch.setattr(registry, "_instances", [])
    monkeypatch.setattr(registry, "_last_reap_ts", [0.0])
    monkeypatch.setattr(registry, "_debug_log", lambda *args, **kwargs: None)


@pytest.mark.parametrize("state", ["starting", "analyzing"])
def test_pending_instance_survives_until_startup_deadline(monkeypatch, isolated_registry, state):
    now = registry._now()
    entry = {
        "pid": 123,
        "port": 10000,
        "ready": False,
        "lifecycle_state": state,
        "health": "healthy",
        "started": now - 60,
        "last_seen_at": now - 60,
    }
    registry._instances.append(entry)
    probe = Mock(return_value=False)
    monkeypatch.setattr(registry, "_probe_port_alive", probe)

    assert registry._reap_dead_instances() == 0
    assert registry._reap_stale_pending_instances() == 0
    assert registry._instances == [entry]
    probe.assert_not_called()


@pytest.mark.parametrize("state", ["starting", "analyzing"])
def test_pending_instance_expires_despite_healthy_transport(isolated_registry, state):
    registry._instances.append({
        "pid": 123,
        "port": 10000,
        "ready": False,
        "lifecycle_state": state,
        "health": "healthy",
        "started": registry._now() - registry.PENDING_INSTANCE_TTL_SECONDS - 1,
    })

    assert registry._reap_stale_pending_instances() == 1
    assert registry._instances == []


@pytest.mark.parametrize("health", ["healthy", "degraded", "error", "unresponsive", "unreachable"])
def test_started_instance_is_not_subject_to_pending_ttl(isolated_registry, health):
    entry = {
        "pid": 123,
        "port": 10000,
        "ready": True,
        "lifecycle_state": "ready",
        "health": health,
        "started": registry._now() - 3600,
    }
    registry._instances.append(entry)

    assert registry._reap_stale_pending_instances() == 0
    assert registry._instances == [entry]


def test_expired_pending_instance_can_be_reaped_even_with_recent_heartbeat(isolated_registry):
    registry._instances.append({
        "pid": 123,
        "port": 10000,
        "ready": False,
        "lifecycle_state": "analyzing",
        "started": registry._now() - registry.PENDING_INSTANCE_TTL_SECONDS - 1,
        "last_seen_at": registry._now(),
    })
    assert registry._reap_stale_pending_instances() == 1


def test_dead_ready_instance_is_still_probed(monkeypatch, isolated_registry):
    registry._instances.append({"pid": 123, "port": 10000, "ready": True})
    probe = Mock(return_value=False)
    monkeypatch.setattr(registry, "_probe_port_alive", probe)
    assert registry._reap_dead_instances() == 1
    probe.assert_called_once_with(10000)
