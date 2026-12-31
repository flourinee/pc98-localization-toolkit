# SPDX-License-Identifier: GPL-2.0-only
"""Read-only discovery and identity checks through the upstream idamcp-hub CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .errors import ToolkitError
from .io import sha256_file


def resolve_cli(value: str, base: Path) -> Path | None:
    """Resolve an explicit path, a command on PATH, or uv's user tool installation."""
    if not value:
        return None
    if "/" in value or "\\" in value:
        path = (base / Path(value).expanduser()).resolve()
        return path if path.is_file() else None
    found = shutil.which(value)
    if found:
        return Path(found).absolute()
    if value not in {"idamcp-hub", "idamcp-hub.exe"}:
        return None
    bin_dir = Path(os.environ.get("UV_TOOL_BIN_DIR") or Path.home() / ".local" / "bin")
    path = bin_dir / ("idamcp-hub.exe" if os.name == "nt" else "idamcp-hub")
    return path.absolute() if path.is_file() else None


def _run(cli: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            [str(cli), *args],
            capture_output=True,
            encoding="utf-8",
            timeout=20,
            env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"),
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolkitError(f"idamcp-hub {args[0]} timed out") from exc
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ToolkitError(f"idamcp-hub {args[0]} exited {result.returncode}: {detail[:500]}")
    return result.stdout.strip()


def _query(cli: Path, *args: str) -> Any:
    try:
        result = json.loads(_run(cli, *args))
    except json.JSONDecodeError as exc:
        raise ToolkitError(f"invalid JSON from idamcp-hub {args[0]}") from exc
    if isinstance(result, dict) and "error" in result:
        raise ToolkitError(f"idamcp-hub {args[0]}: {result['error']}")
    return result


def check_hub(
    cli: Path,
    *,
    instance_id: str | None = None,
    expected_input: Path | None = None,
    expected_python: Path | None = None,
) -> dict[str, Any]:
    """Inspect an existing session without opening a file or changing database state."""
    version = _run(cli, "--version")
    if not version.startswith("idamcp-hub "):
        raise ToolkitError("expected the upstream idamcp-hub CLI")
    config = _query(cli, "config", "show")
    if not isinstance(config, dict) or not isinstance(config.get("ida_python"), (str, type(None))):
        raise ToolkitError("invalid idamcp-hub configuration")
    python = config.get("ida_python")
    if python and python != "auto":
        worker = Path(python).expanduser().resolve()
        if not worker.is_file():
            raise ToolkitError(f"configured idalib interpreter is missing: {worker}")
        if expected_python is not None and not worker.samefile(expected_python):
            raise ToolkitError("ida.python differs from the interpreter selected by idamcp-hub")
        python = str(worker)

    entries = _query(cli, "instances", "list", "--json")
    if not isinstance(entries, list):
        raise ToolkitError("expected an array of IDA instances")
    live: dict[str, dict[str, Any]] = {}
    for row in entries:
        key = row.get("instance_id") if isinstance(row, dict) else None
        if not isinstance(key, str) or not key or key in live:
            raise ToolkitError("missing or duplicate IDA instance_id")
        live[key] = {k: row.get(k) for k in ("instance_id", "pid", "headless", "input_file", "database_path")}
    report = {
        "cli": str(cli),
        "version": version.split(maxsplit=1)[1],
        "ida_python": python,
        "instances": list(live.values()),
    }
    if instance_id is None:
        if not live:
            return {**report, "ok": expected_input is None, "status": "idle"}
        if len(live) > 1:
            return {**report, "ok": False, "status": "instance_ambiguous", "error": "specify --instance-id"}
        instance_id = next(iter(live))
    if instance_id not in live:
        return {**report, "ok": False, "status": "instance_not_found", "instance_id": instance_id}

    # The upstream CLI otherwise picks the latest instance, unlike MCP's stateless routing.
    meta = _query(cli, "tool", "call", "get_metadata", "--id", instance_id, "--timeout", "10", "--params", "{}")
    if not isinstance(meta, dict) or not isinstance(meta.get("input_file"), str) or not meta["input_file"]:
        raise ToolkitError("get_metadata did not identify an input file")
    actual = Path(meta["input_file"]).resolve()
    listed = live[instance_id]["input_file"]
    if listed and (not isinstance(listed, str) or Path(listed).resolve() != actual):
        raise ToolkitError("IDA input changed between discovery and metadata lookup")
    if expected_input is not None:
        if actual != expected_input.resolve():
            raise ToolkitError("selected IDA instance has a different input path")
        if not meta.get("hash"):
            raise ToolkitError("IDA did not return an input SHA-256 for comparison")
        if sha256_file(expected_input) != str(meta["hash"]).lower():
            raise ToolkitError("IDA input SHA-256 mismatch")
    return {**report, "ok": True, "status": "connected", "instance_id": instance_id, "metadata": meta}
