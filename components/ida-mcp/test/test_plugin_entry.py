import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import ida_mcp


def test_plugin_entry_can_coexist_with_legacy_mcp_plugin(monkeypatch):
    class PluginBase:
        pass

    class IDAMCPPlugin(PluginBase):
        pass

    callbacks = {}
    runtime = SimpleNamespace(register_host_callbacks=lambda **kw: callbacks.update(kw))
    monkeypatch.setitem(sys.modules, "idaapi", SimpleNamespace(plugin_t=PluginBase))
    monkeypatch.setitem(sys.modules, "ida_kernwin", SimpleNamespace())
    monkeypatch.setattr(ida_mcp, "plugin_runtime", runtime, raising=False)
    # Avoid processing an external Python installation's .pth files in this test.
    monkeypatch.setenv("IDAMCP_PYTHONPATH", str(Path(__file__)))
    entry = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ida_mcp.py"))

    plugin = entry["PLUGIN_ENTRY"]()
    assert isinstance(plugin, PluginBase)
    assert type(plugin).__name__ != IDAMCPPlugin.__name__
    assert plugin.wanted_name == "IDA-MCP"
    assert set(callbacks) == {"tick_loop_fn", "prime_paths_fn"}
