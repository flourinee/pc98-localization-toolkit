# SPDX-License-Identifier: GPL-2.0-only
"""Deterministic, block-local patches. An explicit file list keeps unrelated player state out of scope."""

from __future__ import annotations

from base64 import b64encode, b64decode
from pathlib import Path, PureWindowsPath
import re
from typing import Any
import zlib

from .io import atomic_json, digest, fingerprint, read_json, protect_inputs
from .static_op_spec import require
from .targets import publish

BLOCK = 16384


def difference(original: bytes, target: bytes) -> dict[str, Any]:
    chunks: list[str | None] = []
    for start in range(0, len(target), BLOCK):
        chunk = target[start : start + BLOCK]
        source = original[start : start + BLOCK]
        if source == chunk:
            chunks.append(None)
            continue
        compressor = zlib.compressobj(level=9, zdict=source)
        encoded = compressor.compress(chunk) + compressor.flush()
        chunks.append(b64encode(encoded).decode("ascii"))
    return {"source": digest(original), "result": digest(target), "size": len(target), "blocks": chunks}


def apply(original: bytes, patch: dict[str, Any], *, capacity: int = 512 << 20) -> bytes:
    size, blocks = patch["size"], patch["blocks"]
    require(
        type(size) is int and 0 <= size <= capacity and len(blocks) == (size + BLOCK - 1) // BLOCK, "bad delta size"
    )
    require(digest(original) == patch["source"], "unknown source revision")
    result = bytearray()
    for i, payload in enumerate(blocks):
        start = i * BLOCK
        chunk = original[start : start + BLOCK]
        expected = min(size - start, BLOCK)
        if payload is not None:
            require(isinstance(payload, str) and len(payload) <= 2 * BLOCK, "invalid block")
            decoder = zlib.decompressobj(zdict=chunk)
            try:
                chunk = decoder.decompress(b64decode(payload, validate=True), expected + 1)
            except zlib.error as exc:
                raise ValueError("corrupt delta") from exc
            require(decoder.eof and not decoder.unused_data, "incomplete or trailing block")
        require(len(chunk) == expected, "wrong block length")
        result.extend(chunk)
    require(digest(result) == patch["result"], "rebuilt checksum mismatch")
    return bytes(result)


def source_path(root: Path, name: str) -> Path:
    windows = PureWindowsPath(name)
    require(
        bool(windows.parts)
        and windows.as_posix() == name
        and not windows.anchor
        and ":" not in name
        and ".." not in windows.parts
        and not any(re.fullmatch(r"(?i)(?:con|prn|aux|nul|com[1-9]|lpt[1-9])", p.split(".")[0]) for p in windows.parts)
        and all(part == part.rstrip(" .") for part in windows.parts),
        "invalid package path",
    )
    source = root.resolve() / name
    require(source.resolve() == source and source.is_file(), "missing or linked input")
    return source


def pack(original: Path, target: Path, names: list[str], output: Path) -> None:
    require(bool(names) and len({s.casefold() for s in names}) == len(names), "duplicate or empty selection")
    require(not any(output.resolve().is_relative_to(p.resolve()) for p in (original, target)), "package inside input")
    changes = {}
    for name in sorted(names):
        a, b = (source_path(root, name).read_bytes() for root in (original, target))
        patch = difference(a, b)
        require(apply(a, patch) == b, "round trip failed")
        changes[name] = patch
    atomic_json(
        output, {"format": "pc98-delta-v1", "files": changes, "fingerprint": fingerprint(changes)}, overwrite=False
    )


def install(original: Path, package: Path, output: Path, *, restore: bool = False) -> None:
    protect_inputs(output, [original, package])
    require(not output.resolve().is_relative_to(original.resolve()), "install outside the original tree")
    data = read_json(package)
    changes = data["files"]
    require(
        data["format"] == "pc98-delta-v1"
        and isinstance(changes, dict)
        and bool(changes)
        and data["fingerprint"] == fingerprint(changes)
        and len({s.casefold() for s in changes}) == len(changes),
        "invalid delta manifest",
    )
    artifacts = {}
    for name, change in changes.items():
        raw = source_path(original, name).read_bytes()
        patched = apply(raw, change)
        artifacts[name] = raw if restore else patched
    publish(output, artifacts, expected={k: v["result" if restore else "source"] for k, v in changes.items()})
