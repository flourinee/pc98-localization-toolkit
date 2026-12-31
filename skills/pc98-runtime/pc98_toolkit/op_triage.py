# SPDX-License-Identifier: GPL-2.0-only
"""Locate the first undecodable instruction in each stream without guessing how to resume."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from .errors import AdapterError, require
from .io import digest, protect_inputs
from .static_adapter import SpecAdapter
from .static_op_spec import LoadedSpec


def first_failure(adapter: SpecAdapter, raw: bytes) -> tuple[int, str, str] | None:
    state: dict[str, Any] = {}
    cursor = 0
    while cursor < len(raw):
        try:
            token = adapter.decode_next(raw, cursor, state)
            token.validate(raw)
        except AdapterError as error:
            return cursor, "invalid_operand", str(error)
        if token.kind == "unknown":
            return cursor, "unknown_opcode", "没有匹配的指令规则"
        cursor += token.length
    return None


def triage(
    spec: LoadedSpec, root: Path, output: Path, pattern: str, prefix_bytes: int, sample_limit: int
) -> dict[str, Any]:
    root = root.resolve()
    require(root.is_dir(), "请选择脚本目录")
    require(1 <= prefix_bytes <= 16 and 1 <= sample_limit <= 100, "前缀长度为 1 到 16，样本数为 1 到 100")
    require(
        bool(pattern) and not Path(pattern).anchor and ".." not in Path(pattern).parts, "请使用目录内的相对匹配规则"
    )
    require(not output.resolve().is_relative_to(root), "请把报告写在脚本目录外，避免下次扫描把报告当作脚本")
    protect_inputs(output, [item["path"] for item in spec.inputs])
    paths = sorted((p for p in root.glob(pattern) if p.is_file()), key=lambda p: p.relative_to(root).as_posix())
    require(bool(paths), "没有找到匹配的脚本，请检查目录和 --glob")
    inputs = list(spec.inputs)
    problems: list[dict[str, Any]] = []
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for path in paths:
        name = path.relative_to(root).as_posix()
        require(path.resolve().is_relative_to(root), f"{name} 指向脚本目录外")
        try:
            raw = path.read_bytes()
        except OSError as error:
            problems.append({"kind": "read_error", "file": name, "error": str(error)})
            continue
        inputs.append({"role": "consumer_stream", "file": name, "path": str(path), "sha256": digest(raw)})
        failure = first_failure(SpecAdapter(spec, name), raw)
        if failure is None:
            continue
        offset, kind, error_text = failure
        prefix = raw[offset : offset + prefix_bytes].hex().upper()
        sample = {"file": name, "offset": offset, "hex_offset": f"0x{offset:X}"}
        buckets[(kind, prefix)].append(sample)
        problems.append({**sample, "kind": kind, "prefix": prefix, "error": error_text})
    groups = [
        {"kind": kind, "prefix": prefix, "count": len(samples), "samples": samples[:sample_limit]}
        for (kind, prefix), samples in sorted(buckets.items(), key=lambda pair: (-len(pair[1]), pair[0]))
    ]
    return {
        "format": "pc98-op-triage-v1",
        "ok": not problems,
        "adapter_id": spec.data["adapter_id"],
        "semantics_complete": spec.semantics_complete,
        "prefix_bytes": prefix_bytes,
        "checked": len(paths),
        "decoded": len(paths) - len(problems),
        "groups": groups,
        "problems": problems,
        "inputs": inputs,
    }
