# SPDX-License-Identifier: GPL-2.0-only
"""Storage-independent, row-major AliceSoft pixels with no inferred transparency."""

from __future__ import annotations

from dataclasses import dataclass

from .. import native
from ..errors import ToolkitError


def transform(name: str, data: bytes, *geometry: int, automatic: bool = True) -> bytes | None:
    """Select a whole plane at once. A rejected native stream must never be retried."""
    kernel = native.resolve(name, native.PACKAGE.parents[1], automatic=automatic)
    if kernel is None:
        return None
    try:
        return bytes(kernel(bytes(data), *geometry))
    except ValueError as exc:
        raise ToolkitError(str(exc)) from exc


def dimensions(width: int, height: int) -> None:
    if width <= 0 or height <= 0 or width * height > 16_777_216:
        raise ToolkitError("invalid or oversized raster")


@dataclass(frozen=True)
class Raster:
    width: int
    height: int
    depth: int
    pixels: bytes  # one index per pixel, little-endian RGB565, or RGB24
    x: int = 0
    y: int = 0
    palette: bytes = b""  # RGB triples
    alpha: bytes = b""  # separate 8-bit channel
    bank: int = 0

    def __post_init__(self) -> None:
        dimensions(self.width, self.height)
        count = self.width * self.height
        stride = {4: 1, 8: 1, 16: 2, 24: 3}.get(self.depth)
        mask_only = self.depth == 24 and not self.pixels and bool(self.alpha)
        if not stride or (not mask_only and len(self.pixels) != count * stride):
            raise ToolkitError("inconsistent pixel depth or length")
        if len(self.palette) != {4: 48, 8: 768}.get(self.depth, 0):
            raise ToolkitError("inconsistent palette")
        if self.alpha and (self.depth < 16 or len(self.alpha) != count):
            raise ToolkitError("inconsistent alpha")
        if self.depth == 4 and (max(self.pixels) > 15 or any(c % 17 for c in self.palette)):
            raise ToolkitError("index or component cannot be encoded in four bits")
        if not (0 <= self.x <= 0xFFFFFFFF and 0 <= self.y <= 0xFFFFFFFF and 0 <= self.bank <= 255):
            raise ToolkitError("invalid raster origin or bank")
        if self.depth != 4 and self.bank:
            raise ToolkitError("only VSP has a palette bank")


class Stream:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def take(self, size: int) -> bytes:
        start = self.pos
        self.pos += size
        if self.pos > len(self.data):
            raise ToolkitError("truncated image data")
        return self.data[start : self.pos]

    def byte(self) -> int:
        return self.take(1)[0]
