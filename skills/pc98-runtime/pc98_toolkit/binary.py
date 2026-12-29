# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

from pathlib import PurePosixPath
import struct

from . import native
from .errors import ToolkitError


def check_int(value: object, label: str, low: int | None = None, high: int | None = None) -> int:
    if type(value) is not int or (low is not None and value < low) or (high is not None and value > high):
        raise ToolkitError(f"{label}: invalid integer {value!r} (bounds {low}..{high})")
    return value


def u16le(data: bytes | bytearray, offset: int = 0) -> int:
    return int(struct.unpack_from("<H", data, offset)[0])


def u32le(data: bytes | bytearray, offset: int = 0) -> int:
    return int(struct.unpack_from("<I", data, offset)[0])


def safe_relative_posix(value: str) -> str:
    path = PurePosixPath(value.replace("\\", "/"))
    if not path.parts or path.is_absolute() or ".." in path.parts or ":" in value or "\x00" in value:
        raise ToolkitError(f"unsafe relative file path: {value!r}")
    return path.as_posix()


def difference_runs(left: bytes, right: bytes, base: int = 0) -> list[dict[str, object]]:
    kernel = native.resolve("difference_runs", native.PACKAGE.parents[1])
    if kernel is not None:
        return [make_run(left, right, start, end, base) for start, end in kernel(bytes(left), bytes(right))]
    common = min(len(left), len(right))
    runs: list[dict[str, object]] = []
    start: int | None = None
    for page in range(0, common, 4096):
        end = min(page + 4096, common)
        if left[page:end] == right[page:end]:
            if start is not None:
                runs.append(make_run(left, right, start, page, base))
                start = None
            continue
        for i in range(page, end):
            if left[i] != right[i]:
                if start is None:
                    start = i
            elif start is not None:
                runs.append(make_run(left, right, start, i, base))
                start = None
    if start is not None or len(left) != len(right):
        runs.append(make_run(left, right, common if start is None else start, max(len(left), len(right)), base))
    return runs


def make_run(left: bytes, right: bytes, start: int, end: int, base: int) -> dict[str, object]:
    return {
        "offset": base + start,
        "length": end - start,
        "original_hex": left[start:end].hex(" "),
        "candidate_hex": right[start:end].hex(" "),
    }
