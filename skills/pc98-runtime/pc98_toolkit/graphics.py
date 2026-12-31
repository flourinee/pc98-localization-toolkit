# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import ToolkitError
from .native import resolve

_SKILLS = Path(__file__).resolve().parents[2]
# Each source bit becomes the low bit of one byte, in display order.
_EXPAND = tuple(sum(((n >> i) & 1) << (i * 8) for i in range(8)) for n in range(256))


def decode_planar(raw: bytes | bytearray) -> bytes:
    plane = 0x8000
    if len(raw) != 4 * plane:
        raise ToolkitError("Expected exactly four concatenated 0x8000-byte planes")
    fn = resolve("decode_planar", _SKILLS)
    if fn:
        return bytes(fn(bytes(raw)))
    planes = [raw[start : start + 32000] for start in range(0, len(raw), plane)]
    return b"".join(
        (_EXPAND[a] | _EXPAND[b] << 1 | _EXPAND[c] << 2 | _EXPAND[d] << 3).to_bytes(8, "big")
        for a, b, c, d in zip(*planes, strict=True)
    )


def pack_rows(rows: Sequence[str]) -> bytes:
    stride = (len(rows[0]) + 7) // 8
    return b"".join(int(row.ljust(stride * 8, "0"), 2).to_bytes(stride, "big") for row in rows)


def png_bytes(rows: Sequence[str]) -> bytes:
    from PIL import Image

    image = Image.frombytes("1", (len(rows[0]), len(rows)), pack_rows(rows), "raw", "1;I")
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    indices: bytes
    palette: tuple[tuple[int, int, int], ...]
    transparent_index: int | None = None

    def validate(self) -> Frame:
        if self.width <= 0 or self.height <= 0 or len(self.indices) != self.width * self.height:
            raise ToolkitError("invalid geometry or pixel count")
        if not 1 <= len(self.palette) <= 256 or any(
            len(c) != 3 or any(not 0 <= v <= 255 for v in c) for c in self.palette
        ):
            raise ToolkitError("palette requires 1..256 RGB8 triples")
        if max(self.indices, default=0) >= len(self.palette):
            raise ToolkitError("pixel index outside palette")
        if self.transparent_index is not None and not 0 <= self.transparent_index < len(self.palette):
            raise ToolkitError("invalid transparent index")
        return self

    def rgba(self) -> list[tuple[int, int, int, int]]:
        return [(0, 0, 0, 0) if i == self.transparent_index else (*self.palette[i], 255) for i in self.indices]


def pixel_difference(left: Sequence[object], right: Sequence[object], width: int, height: int) -> dict[str, Any]:
    """Compare width*height pixels on each side, as established by the caller."""
    count, x0, y0, x1, y1 = 0, width, height, -1, -1
    for i, (a, b) in enumerate(zip(left, right, strict=True)):
        if a != b:
            count += 1
            x, y = i % width, i // width
            x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
    return {"count": count, "bbox_inclusive": [x0, y0, x1, y1] if count else None}


def _colors(frame: Frame) -> list[int]:
    # Transparent entries compare as zero irrespective of the hidden RGB value.
    return [
        0 if i == frame.transparent_index else (r << 24 | g << 16 | b << 8 | 255)
        for i, (r, g, b) in enumerate(frame.palette)
    ]


def compare_frames(before: Frame, after: Frame) -> dict[str, Any]:
    """Compare valid frames; loaders/Frame.validate establish pixel and palette shape."""
    if (before.width, before.height) != (after.width, after.height):
        raise ToolkitError("geometry differs; resampling/alignment must be explicit outside comparison")
    fn = resolve("compare_indexed", _SKILLS)
    if fn:
        differences = fn(
            bytes(before.indices), bytes(after.indices), before.width, before.height, _colors(before), _colors(after)
        )
        indices, rgba = (dict(count=count, bbox_inclusive=box) for count, box in differences)
    else:
        indices = pixel_difference(before.indices, after.indices, before.width, before.height)
        rgba = pixel_difference(before.rgba(), after.rgba(), before.width, before.height)
    changed = [
        i
        for i in range(max(len(before.palette), len(after.palette)))
        if (before.palette[i] if i < len(before.palette) else None)
        != (after.palette[i] if i < len(after.palette) else None)
    ]
    transparency_equal = before.transparent_index == after.transparent_index
    return {
        "pixel_indices": indices,
        "visible_rgba": rgba,
        "palette_equal": not changed,
        "palette_changed_indices": changed,
        "transparency_equal": transparency_equal,
        "visible_rgba_identical": not rgba["count"],
        "identical": not indices["count"] and not changed and transparency_equal,
        "geometry": {"width": before.width, "height": before.height},
    }


def prepare_output(directory: Path, previews: bool) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    previous = directory / "comparison.json"
    if (
        not previews
        and previous.is_file()
        and json.loads(previous.read_text(encoding="utf-8")).get("run_options", {}).get("previews")
    ):
        for name in ("before.png", "after.png"):
            (directory / name).unlink(missing_ok=True)
