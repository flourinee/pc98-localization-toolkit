# SPDX-License-Identifier: GPL-2.0-only
"""Lossless ZL4/ZL8 transport for uncompressed, indexed BMP files."""

import struct
import zlib

from ..errors import ToolkitError
from .qnt import inflate
from .raster import dimensions


def _magic(bmp: bytes) -> bytes:
    if len(bmp) < 54 or len(bmp) > 64 << 20 or bmp[:2] != b"BM":
        raise ToolkitError("invalid BMP header")
    size, start, dib, width, height, planes, depth, compression = struct.unpack_from("<I4xIIiiHHI", bmp, 2)
    dimensions(width, abs(height))
    if (
        size != len(bmp)
        or dib < 40
        or planes != 1
        or depth not in (4, 8)
        or compression
        or start < 14 + dib
        or start + ((width * depth + 31) // 32) * 4 * abs(height) > size
    ):
        raise ToolkitError("invalid indexed BMP geometry")
    count = struct.unpack_from("<I", bmp, 46)[0] or (1 << depth)
    if count > 1 << depth or 14 + dib + count * 4 > start:
        raise ToolkitError("invalid indexed BMP palette")
    return b"ZL4\0" if depth == 4 else b"ZL8\0"


def decode_zl(raw: bytes) -> bytes:
    if len(raw) < 16:
        raise ToolkitError("truncated ZL header")
    magic, length, bound, reserved = struct.unpack_from("<4sIII", raw)
    if reserved or length != len(raw) - 16 or not 0 < bound <= 64 << 20:
        raise ToolkitError("invalid ZL header")
    bmp = inflate(raw[16:], bound)
    if magic != _magic(bmp):
        raise ToolkitError("ZL and BMP depths differ")
    return bmp


def encode_zl(bmp: bytes, *, template: bytes | None = None) -> bytes:
    if template is not None and decode_zl(template) == bmp:
        return template
    magic = _magic(bmp)
    compressed = zlib.compress(bmp, 9)
    return struct.pack("<4sIII", magic, len(compressed), (len(bmp) + 4095) & ~4095, 0) + compressed
