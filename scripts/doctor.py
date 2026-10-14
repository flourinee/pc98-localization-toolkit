#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only interpreter/dependency/configuration checks; never starts native programs."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import sys
from urllib.parse import urlparse

from bundle import ROOT, read_json

def inspect(config=None, require_native=False):
    dependencies = {}
    for name in ("Pillow", "fonttools", "PyYAML"):
        try:
            dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            dependencies[name] = None
    data = read_json(config) if config else read_json(ROOT / "config.example.json")
    if data.get("format") != "pc98-toolkit-local-config-v1":
        raise ValueError("unsupported local config")
    base = Path(config).resolve().parent if config else ROOT
    native = {}
    for section, fields in (("ida", ("executable", "python", "cli")), ("dosbox_x", ("executable", "font"))):
        for field in fields:
            value = data.get(section, {}).get(field, "")
            if not isinstance(value, str):
                raise ValueError(f"{section}.{field} must be a path string")
            native[section + "." + field] = {"configured": bool(value), "exists": bool(value) and (base / value).is_file()}
    value = data.get("ffmpeg", "")
    native["ffmpeg"] = {"configured": bool(value), "exists": bool(value) and (base / value).is_file()}
    endpoint = urlparse(data.get("ida", {}).get("gateway_url", ""))
    if endpoint.scheme not in ("http", "https") or not endpoint.hostname or endpoint.username or endpoint.password:
        raise ValueError("gateway_url must be an HTTP URL without embedded credentials")
    python_ok = sys.version_info >= (3, 11)
    return {
        "python": sys.version.split()[0], "python_supported": python_ok,
        "dependencies": dependencies, "native_paths": native,
        "native_required": require_native,
        "ok": python_ok and all(dependencies.values()) and (not require_native or all(v["exists"] for k, v in native.items() if k != "ffmpeg")),
        "scope": "Filesystem and installed package inspection only; no gateway, IDA, emulator or native game execution.",
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--require-native", action="store_true")
    args = parser.parse_args()
    try:
        result = inspect(args.config, args.require_native)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(str(error))

if __name__ == "__main__":
    raise SystemExit(main())
