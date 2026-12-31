# SPDX-License-Identifier: GPL-2.0-only
"""Optional, deployment-local compute functions."""

from __future__ import annotations

import functools
import importlib
import importlib.machinery
import os
import sysconfig
from collections.abc import Callable, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any, cast

from .errors import ToolkitError
from .io import read_json, sha256_file

API = 2
MANIFEST = "native-manifest.json"
MODULE = "_pc98_native"
PACKAGE = Path(__file__).resolve().parent
FILENAME = MODULE + importlib.machinery.EXTENSION_SUFFIXES[0]
# LZSS decode, bitmap verification, field writes and binary comparison remain opt-in.
ENABLED = frozenset(
    {
        "lzss_compress",
        "decode_planar",
        "compare_indexed",
        "pcm_stats",
        "mode1_payloads",
        "qnt_decode",
        "qnt_encode",
        "vsp_decode",
        "vsp_encode",
        "pms_decode",
        "pms_encode",
    }
)
_used: set[str] = set()


def capabilities(module: ModuleType) -> list[str]:
    return sorted(k for k in dir(module) if not k.startswith("_") and callable(getattr(module, k)))


def compatible(info: dict[str, Any]) -> bool:
    return (
        info.get("format") == "pc98-native-v1"
        and info.get("api") == API
        and info.get("filename") == FILENAME
        and info.get("platform") == sysconfig.get_platform()
    )


@functools.cache
def _extension() -> ModuleType | None:
    manifest = PACKAGE / MANIFEST
    if not manifest.is_file():
        return None
    info = read_json(manifest)
    if not isinstance(info, dict) or info.get("format") != "pc98-native-v1":
        raise ToolkitError("invalid native manifest")
    if not compatible(info):
        return None
    binary = PACKAGE / FILENAME
    if binary.is_symlink():
        raise ToolkitError("native extension cannot be a link")
    module = importlib.import_module("." + MODULE, __package__)
    if not module.__file__ or Path(module.__file__).resolve() != binary or getattr(module, "API_VERSION", None) != API:
        raise ToolkitError("native extension differs from manifest")
    return module


def resolve(name: str, skills: Path, *, automatic: bool = True) -> Callable[..., Any] | None:
    mode = os.environ.get("PC98_BACKEND", "auto")
    if mode not in ("python", "auto", "native"):
        raise ToolkitError("PC98_BACKEND must be python, native or auto")
    if mode == "python" or (mode == "auto" and (not automatic or name not in ENABLED)):
        return None
    if skills != PACKAGE.parents[1]:
        raise ToolkitError("a different pc98-runtime deployment is loaded")
    module = _extension()
    fn = getattr(module, name, None)
    if not callable(fn):
        if mode == "native":
            raise ToolkitError(f"required native capability unavailable: {name}")
        return None
    _used.add(name)
    return cast(Callable[..., Any], fn)


def selftest() -> None:
    """Test the installed extension directly before publishing a staged runtime."""
    info = read_json(PACKAGE / MANIFEST)
    if not isinstance(info, dict) or not compatible(info):
        raise ToolkitError("incompatible native manifest")
    if sha256_file(PACKAGE / FILENAME) != info.get("sha256"):
        raise ToolkitError("native extension hash mismatch")
    module = _extension()
    if module is None or capabilities(module) != info.get("capabilities"):
        raise ToolkitError("missing or incompatible native extension")
    p = (4096, 18, 3, 4078, 1, 2, 0, False, False)
    packed = bytes.fromhex("01 41 00 0f")
    if module.lzss_compress(b"A" * 19, p) != packed or module.lzss_decompress(packed, 19, p) != b"A" * 19:
        raise ToolkitError("native LZSS self-test failed")
    if module.decode_planar(bytes(131072)) != bytes(256000):
        raise ToolkitError("native VRAM self-test failed")
    if module.compare_indexed(b"\0", b"\1", 1, 1, [1], [0, 1]) != [(1, [0, 0, 0, 0]), (0, None)]:
        raise ToolkitError("native palette self-test failed")
    if module.pcm_stats(b"\0\0\0\x80" * 4, 4) != (4, 4, 4, 1 << 31, 1, 0):
        raise ToolkitError("native PCM self-test failed")
    if module.relocate_fields(bytes(3), ((1, 2, -2, True, True),)) != b"\0\xff\xfe":
        raise ToolkitError("native relocation self-test failed")
    if module.difference_runs(b"abc", b"xxcy") != [[0, 2], [3, 4]]:
        raise ToolkitError("native binary comparison self-test failed")
    for name, args, expected in (
        ("qnt_decode", (b"z", 1, 1, 1), b"z"),
        ("qnt_encode", (b"xy", 2, 1, 1), b"x\xff"),
        ("pms_decode", (b"\xfd\0!", 4, 1, 1), b"!!!!"),
        ("pms_encode", (b"!!!!", 4, 1, 1), b"\xfd\0!"),
        ("vsp_decode", (b"\0\0" * 4, 8, 1), bytes(8)),
        ("vsp_encode", (bytes(8), 8, 1), b"\x07\0" * 4),
    ):
        if hasattr(module, name) and getattr(module, name)(*args) != expected:
            raise ToolkitError(f"native {name} self-test failed")
    if hasattr(module, "mode1_payloads"):
        raw = bytes.fromhex("00 ff ff ff ff ff ff ff ff ff ff 00 00 02 00 01") + bytes(2048)
        if module.mode1_payloads(raw + bytes.fromhex("c513682b") + bytes(284), 0) != bytes(2048):
            raise ToolkitError("native Mode 1 self-test failed")
    sample = (bytes(4), 4, True, True)
    if module.verify_bitmap(sample, None, 8, 1, 1, 1, [(0, 0)]) != ([0], 0, 0):
        raise ToolkitError("native bitmap self-test failed")


def used_capabilities() -> frozenset[str]:
    return frozenset(_used)


# offset, byte width, final integer value, signed, big endian.
Field = tuple[int, int, int, bool, bool]


def _relocate_python(data: bytes, fields: Sequence[Field]) -> bytes:
    out = bytearray(data)
    for offset, width, value, signed, big in fields:
        out[offset : offset + width] = value.to_bytes(width, "big" if big else "little", signed=signed)
    return bytes(out)


def relocate_fields(data: bytes, fields: Sequence[Field]) -> bytes:
    """Apply a sorted, non-overlapping batch. Neither the fields nor input are mutated."""
    records = tuple(fields)
    kernel = resolve("relocate_fields", PACKAGE.parents[1])
    if kernel is not None and getattr(_extension(), "STRICT_FIELDS", False) is True:
        try:
            return cast(bytes, kernel(bytes(data), records))
        except (ValueError, TypeError, RuntimeError):
            # Revalidate rejected input in Python to retain error priority, types and messages.
            _validate_fields(len(data), records)
            raise
    _validate_fields(len(data), records)
    if kernel is not None:
        return cast(bytes, kernel(bytes(data), records))
    return _relocate_python(data, records)


def _validate_fields(size: int, records: Sequence[Field]) -> None:
    end = 0
    for offset, width, value, signed, big in records:
        if (
            type(offset) is not int
            or type(width) is not int
            or type(value) is not int
            or type(signed) is not bool
            or type(big) is not bool
        ):
            raise ToolkitError("invalid relocation field types")
        if width not in (1, 2, 4) or offset < end or offset + width > size:
            raise ToolkitError("invalid or overlapping relocation field")
        limit = 1 << (8 * width - signed)
        if not (-limit if signed else 0) <= value < limit:
            raise ToolkitError("relocation value out of range")
        end = offset + width
