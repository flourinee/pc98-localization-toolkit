# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pc98_toolkit.io import atomic_write
from pc98_toolkit.native import resolve

from .font_map import FontLayout, FontMap
from .sjis import FontToolError


class Bmp1Image:
    """Mutable uncompressed 1-bpp BMP that preserves all non-pixel bytes."""

    def __init__(
        self,
        data: bytearray,
        pixel_offset: int,
        width: int,
        height: int,
        stride: int,
        black_bit: int,
    ) -> None:
        self.data = data
        self.pixel_offset = pixel_offset
        self.width = width
        self.height = height
        self.stride = stride
        self.black_bit = black_bit
        self.white_bit = 1 - black_bit

    @property
    def abs_width(self) -> int:
        return abs(self.width)

    @property
    def abs_height(self) -> int:
        return abs(self.height)

    @classmethod
    def load(cls, path: str | Path) -> "Bmp1Image":
        path = Path(path)
        try:
            data = bytearray(path.read_bytes())
        except OSError as exc:
            raise FontToolError(f"cannot read BMP {path}: {exc}") from exc
        if len(data) < 62 or data[:2] != b"BM":
            raise FontToolError(f"not a BMP file: {path}")
        pixel_offset = int.from_bytes(data[10:14], "little")
        dib_size = int.from_bytes(data[14:18], "little")
        if dib_size < 40 or 14 + dib_size + 8 > len(data):
            raise FontToolError(f"unsupported BMP header: {path}")
        width = int.from_bytes(data[18:22], "little", signed=True)
        height = int.from_bytes(data[22:26], "little", signed=True)
        planes = int.from_bytes(data[26:28], "little")
        bpp = int.from_bytes(data[28:30], "little")
        compression = int.from_bytes(data[30:34], "little")
        if planes != 1 or bpp != 1 or compression != 0:
            raise FontToolError("BMP must be uncompressed 1-bpp with one plane")
        if width <= 0 or height == 0 or pixel_offset < 14 + dib_size + 8:
            raise FontToolError("invalid BMP dimensions or overlapping palette")
        stride = ((abs(width) + 31) // 32) * 4
        if pixel_offset + stride * abs(height) > len(data):
            raise FontToolError(f"truncated BMP pixel data: {path}")
        palette_offset = 14 + dib_size
        brightness: list[int] = []
        for index in range(2):
            blue, green, red = data[palette_offset + index * 4 : palette_offset + index * 4 + 3]
            brightness.append(red * 299 + green * 587 + blue * 114)
        return cls(data, pixel_offset, width, height, stride, 0 if brightness[0] <= brightness[1] else 1)

    def require_layout(self, layout: FontLayout) -> None:
        if (self.abs_width, self.abs_height) != (layout.image_width, layout.image_height):
            raise FontToolError(
                f"BMP is {self.abs_width}x{self.abs_height}; layout expects {layout.image_width}x{layout.image_height}"
            )

    def _row_offset(self, y: int) -> int:
        if not 0 <= y < self.abs_height:
            raise FontToolError(f"BMP y is out of range: {y}")
        physical_y = self.abs_height - 1 - y if self.height > 0 else y
        return self.pixel_offset + physical_y * self.stride

    def get_bit(self, x: int, y: int) -> int:
        if not 0 <= x < self.abs_width:
            raise FontToolError(f"BMP x is out of range: {x}")
        offset = self._row_offset(y) + x // 8
        return (self.data[offset] >> (7 - x % 8)) & 1

    def set_bit(self, x: int, y: int, value: int) -> None:
        if value not in {0, 1}:
            raise ValueError("BMP bit must be zero or one")
        if not 0 <= x < self.abs_width:
            raise FontToolError(f"BMP x is out of range: {x}")
        offset = self._row_offset(y) + x // 8
        mask = 1 << (7 - x % 8)
        if value:
            self.data[offset] |= mask
        else:
            self.data[offset] &= ~mask & 0xFF

    def _span(self, x: int, width: int) -> tuple[int, int, int]:
        if x < 0 or width <= 0 or x + width > self.abs_width:
            raise FontToolError("glyph outside bitmap")
        return x // 8, (x + width + 7) // 8, -(x + width) % 8

    def _paint(self, x: int, y: int, width: int, inks: Sequence[int]) -> None:
        start, end, shift = self._span(x, width)
        mask = ((1 << width) - 1) << shift
        for i, ink in enumerate(inks):
            offset = self._row_offset(y + i)
            span = slice(offset + start, offset + end)
            bits = int.from_bytes(self.data[span], "big") & ~mask
            bits |= (ink << shift) ^ (0 if self.black_bit else mask)
            self.data[span] = bits.to_bytes(end - start, "big")

    def clear(self, x: int, y: int, width: int, height: int) -> None:
        self._paint(x, y, width, [0] * height)

    def blit_mask(self, x: int, y: int, rows: Sequence[Sequence[bool]]) -> None:
        if not rows or any(len(r) != len(rows[0]) for r in rows):
            raise FontToolError("expected rectangular glyph mask")
        self._paint(x, y, len(rows[0]), [int("".join("1" if bit else "0" for bit in r), 2) for r in rows])

    def ink_row(self, y: int) -> int:
        offset = self._row_offset(y)
        size = (self.abs_width + 7) // 8
        bits = int.from_bytes(self.data[offset : offset + size], "big") >> (size * 8 - self.abs_width)
        return bits if self.black_bit else bits ^ ((1 << self.abs_width) - 1)

    def mask_difference(self, x: int, y: int, width: int, rows: Sequence[Sequence[bool]]) -> int:
        """Count pixel differences in ink order, excluding padding and neighbouring slots."""
        self._span(x, width)
        shift = self.abs_width - x - width
        mask = (1 << width) - 1
        count = 0
        for i, row in enumerate(rows):
            expected = 0
            for bit in row:
                expected = (expected << 1) | bit
            count += (((self.ink_row(y + i) >> shift) & mask) ^ expected).bit_count()
        return count

    def black_pixels(self, x: int, y: int, width: int, height: int) -> int:
        self._span(x, width)
        mask = ((1 << width) - 1) << (self.abs_width - x - width)
        return sum((self.ink_row(i) & mask).bit_count() for i in range(y, y + height))

    def write(self, path: str | Path) -> None:
        atomic_write(path, bytes(self.data))


def _pixels(image: Bmp1Image) -> tuple[bytes, int, bool, bool]:
    start = image.pixel_offset
    return (
        bytes(memoryview(image.data)[start : start + image.stride * image.abs_height]),
        image.stride,
        image.height > 0,
        bool(image.black_bit),
    )


def _bitmap_backend() -> Callable[..., Any] | None:
    skills = Path(__file__).resolve().parents[3]
    try:
        return resolve("verify_bitmap", skills)
    except ValueError as exc:
        raise FontToolError(str(exc)) from exc


def verify_bmp(
    font_map: FontMap,
    rendered: Bmp1Image,
    template: Bmp1Image | None = None,
) -> dict[str, object]:
    """Verify dimensions, non-empty glyphs, and optional template protection."""
    rendered.require_layout(font_map.layout)
    if template is not None:
        template.require_layout(font_map.layout)
    fn = _bitmap_backend()
    if fn:
        positions = [(e["glyph_x"], e["glyph_y"]) for e in font_map.entries]
        try:
            indices, changed, outside = fn(
                _pixels(rendered),
                _pixels(template) if template is not None else None,
                rendered.abs_width,
                rendered.abs_height,
                font_map.layout.glyph_width,
                font_map.layout.glyph_height,
                positions,
            )
        except ValueError as exc:
            raise FontToolError(str(exc)) from exc
        return {
            "ok": not indices and outside == 0,
            "mapped_glyphs": len(font_map),
            "empty_glyphs": [font_map.entries[i]["char"] for i in indices],
            "changed_pixels": changed,
            "outside_glyph_changes": outside,
        }

    empty: list[str] = []
    width, height = rendered.abs_width, rendered.abs_height
    gw, gh = font_map.layout.glyph_width, font_map.layout.glyph_height
    ink = [rendered.ink_row(y) for y in range(height)]
    allowed = [0] * height
    for entry in font_map.entries:
        x, y = entry["glyph_x"], entry["glyph_y"]
        if x < 0 or y < 0 or x + gw > width or y + gh > height:
            raise FontToolError("glyph outside bitmap")
        mask = ((1 << gw) - 1) << (width - x - gw)
        if not any(row & mask for row in ink[y : y + gh]):
            empty.append(entry["char"])
        if template is not None:
            for i in range(y, y + gh):
                allowed[i] |= mask
    outside_changes = changed_pixels = 0
    if template is not None:
        for y, bits in enumerate(ink):
            change = bits ^ template.ink_row(y)
            changed_pixels += change.bit_count()
            outside_changes += (change & ~allowed[y]).bit_count()
    return {
        "ok": not empty and outside_changes == 0,
        "mapped_glyphs": len(font_map),
        "empty_glyphs": empty,
        "changed_pixels": changed_pixels,
        "outside_glyph_changes": outside_changes,
    }
