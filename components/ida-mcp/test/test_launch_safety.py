import sys
import time
from unittest.mock import Mock

import pytest

from ida_mcp.proxy import lifecycle


@pytest.mark.parametrize("failure", [PermissionError("denied"), FileExistsError("not a directory")])
def test_unusable_staging_directory_does_not_launch_original(monkeypatch, tmp_path, failure):
    monkeypatch.setattr(lifecycle, "_RESERVED_LAUNCH_PORTS", {10000: time.monotonic()})
    monkeypatch.setattr(lifecycle, "_reserve_launch_port", lambda: 10000)
    monkeypatch.setattr(lifecycle, "get_ida_path", lambda: sys.executable)
    monkeypatch.setattr(lifecycle, "is_wsl_path_bridge_enabled", lambda: False)
    monkeypatch.setattr(lifecycle, "get_open_in_ida_bundle_dir", lambda: str(tmp_path))
    monkeypatch.setattr(lifecycle.os, "makedirs", Mock(side_effect=failure))
    launch = Mock()
    direct_target = Mock(return_value=(__file__, None))
    monkeypatch.setattr(lifecycle.subprocess, "Popen", launch)
    monkeypatch.setattr(lifecycle, "_use_direct_target_file", direct_target)
    monkeypatch.setattr(lifecycle.registry, "register_pending_instance", Mock())

    result = lifecycle.open_in_ida(__file__)

    assert "error" in result
    assert str(failure) in result["error"]
    launch.assert_not_called()
    direct_target.assert_not_called()
    assert lifecycle._RESERVED_LAUNCH_PORTS == {}


def test_path_bridge_failure_releases_launch_port(monkeypatch):
    monkeypatch.setattr(lifecycle, "_RESERVED_LAUNCH_PORTS", {10000: time.monotonic()})
    monkeypatch.setattr(lifecycle, "_reserve_launch_port", lambda: 10000)
    monkeypatch.setattr(lifecycle, "get_ida_path", lambda: sys.executable)
    monkeypatch.setattr(lifecycle, "get_open_in_ida_bundle_dir", lambda: None)
    monkeypatch.setattr(lifecycle, "_local_fs_path", lambda value: value)
    monkeypatch.setattr(lifecycle, "is_wsl_path_bridge_enabled", lambda: True)
    monkeypatch.setattr(lifecycle, "_is_host_windows_path", lambda value: False)
    launch = Mock()
    monkeypatch.setattr(lifecycle.subprocess, "Popen", launch)

    result = lifecycle.open_in_ida(__file__)

    assert "error" in result
    launch.assert_not_called()
    assert lifecycle._RESERVED_LAUNCH_PORTS == {}
