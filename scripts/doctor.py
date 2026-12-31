#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check local paths and dependencies. Optionally query the upstream IDA-MCP CLI."""

import argparse
import importlib.metadata
import json
import shutil
import sys
from importlib import import_module
from pathlib import Path

from bundle import ROOT, read_json
from pc98_toolkit.ida import check_hub, resolve_cli


def optional_capabilities():
    """Load optional bindings without opening a window or executing guest code."""
    result = {}
    try:
        tk = import_module("tkinter")
        import_module("tkinter.ttk")
        import_module("tkinter.messagebox")
        result["tk"] = {"available": True, "version": str(tk.TkVersion)}
    except (ImportError, OSError, AttributeError, RuntimeError) as error:
        result["tk"] = {"available": False, "error": str(error)}
    try:
        uc = import_module("unicorn")
        import_module("unicorn.x86_const")
        if not uc.uc_arch_supported(uc.UC_ARCH_X86):
            raise RuntimeError("Unicorn lacks x86 support")
        result["unicorn"] = {"available": True, "version": uc.__version__}
    except (ImportError, OSError, AttributeError, RuntimeError) as error:
        result["unicorn"] = {"available": False, "error": str(error)}
    return result


def inspect(
    config=None,
    require_native=False,
    *,
    check_ida=False,
    instance_id=None,
    ida_input=None,
    require_tk=False,
    require_unicorn=False,
):
    dependencies: dict[str, str | None] = {}
    for name in ("Pillow", "fonttools", "PyYAML"):
        try:
            dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            dependencies[name] = None
    data = read_json(config) if config else read_json(ROOT / "config.example.json")
    if not isinstance(data, dict) or data.get("format") != "pc98-toolkit-local-config-v1":
        raise ValueError("unsupported local config")
    base = Path(config).resolve().parent if config else ROOT
    for section in ("ida", "dosbox_x"):
        if not isinstance(data.get(section, {}), dict):
            raise ValueError(f"{section} must be an object")
    ida = data.get("ida", {})
    cli_value = ida.get("cli", "idamcp-hub")
    if not isinstance(cli_value, str):
        raise ValueError("ida.cli must be a path or command name")
    cli = resolve_cli(cli_value, base)

    def resolve_path(value):
        if not isinstance(value, str):
            raise ValueError("tool paths must be strings")
        if not value:
            return None
        path = (base / Path(value).expanduser()).resolve()
        if path.is_file():
            return path
        if "/" not in value and "\\" not in value:
            found = shutil.which(value)
            if found:
                return Path(found)
        return None

    native = {}
    paths = {}
    for section, fields in (("ida", ("executable", "python")), ("dosbox_x", ("executable", "font"))):
        for field in fields:
            value = data.get(section, {}).get(field, "")
            key = section + "." + field
            paths[key] = resolve_path(value)
            native[key] = {"configured": bool(value), "exists": paths[key] is not None}
    native["ida.cli"] = {"configured": bool(cli_value), "exists": cli is not None}
    value = data.get("ffmpeg", "")
    native["ffmpeg"] = {"configured": bool(value), "exists": resolve_path(value) is not None}
    python_ok = sys.version_info >= (3, 11)
    capabilities = optional_capabilities()
    required = [name for name, enabled in (("tk", require_tk), ("unicorn", require_unicorn)) if enabled]
    result = {
        "python": sys.version.split()[0],
        "python_supported": python_ok,
        "dependencies": dependencies,
        "optional_capabilities": capabilities,
        "required_capabilities": required,
        "native_paths": native,
        "native_required": require_native,
        "ok": (
            python_ok
            and all(dependencies.values())
            and all(capabilities[name]["available"] for name in required)
            and (not require_native or all(v["exists"] for k, v in native.items() if k != "ffmpeg"))
        ),
    }
    if check_ida or instance_id is not None or ida_input is not None:
        try:
            if cli is None:
                raise ValueError("idamcp-hub not found. Set ida.cli in the local config")
            if ida.get("python") and paths["ida.python"] is None:
                raise ValueError("ida.python is configured but missing")
            probe = check_hub(
                cli, instance_id=instance_id, expected_input=ida_input, expected_python=paths["ida.python"]
            )
        except (ValueError, OSError) as error:
            probe = {"ok": False, "status": "error", "error": str(error)}
        result["ida_mcp"] = probe
        result["ok"] = result["ok"] and probe["ok"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--require-native", action="store_true")
    parser.add_argument("--require-tk", action="store_true", help="Require the Tk editor bindings")
    parser.add_argument("--require-unicorn", action="store_true", help="Require Unicorn x86 support")
    parser.add_argument("--check-ida", action="store_true", help="Inspect idamcp-hub and live databases")
    parser.add_argument("--instance-id", help="Inspect this IDA instance, required when several are live")
    parser.add_argument("--ida-input", type=Path, help="Match the selected database to this file by path and SHA-256")
    args = parser.parse_args()
    try:
        result = inspect(
            args.config,
            args.require_native,
            check_ida=args.check_ida,
            instance_id=args.instance_id,
            ida_input=args.ida_input,
            require_tk=args.require_tk,
            require_unicorn=args.require_unicorn,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
