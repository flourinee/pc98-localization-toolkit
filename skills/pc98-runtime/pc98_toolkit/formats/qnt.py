# SPDX-License-Identifier: GPL-2.0-only
"""QNT RGB and optional alpha planes. The v0 writer preserves native block order."""
import struct
import zlib
from collections.abc import Iterator

from ..errors import ToolkitError
from .raster import Raster, dimensions, transform


def inflate(data: bytes, bound: int) -> bytes:
    reader = zlib.decompressobj()
    try:
        result = reader.decompress(data, bound + 1)
    except zlib.error as error:
        raise ToolkitError("invalid DEFLATE stream") from error
    if not reader.eof or reader.unused_data or len(result) > bound:
        raise ToolkitError("truncated, concatenated or oversized DEFLATE stream")
    return result


def _predict(data: bytes, width: int, channels: int, encode: bool) -> bytes:
    out = bytearray(data)
    base = data if encode else out
    pitch = width * channels
    for i in range(channels, len(data)):
        if i < pitch:
            predictor = base[i - channels]
        elif i % pitch < channels:
            predictor = base[i - pitch]
        else:
            predictor = (base[i - channels] + base[i - pitch]) // 2
        out[i] = (predictor - data[i]) & 255
    return bytes(out)


def _indices(width: int, height: int) -> Iterator[int]:
    # B, G, R planes, 2x2 blocks, column-major within each block.
    for channel in (2, 1, 0):
        for y in range(0, height, 2):
            for x in range(0, width, 2):
                for dx, dy in ((0, 0), (0, 1), (1, 0), (1, 1)):
                    if x + dx >= width or y + dy >= height:
                        yield -1
                    else:
                        yield ((y + dy) * width + x + dx) * 3 + channel


def _plane(data: bytes, w: int, h: int, channels: int, encode: bool) -> bytes:
    if not data:
        return b""
    result = transform("qnt_encode" if encode else "qnt_decode", data, w, h, channels)
    if result is not None:
        return result
    if channels == 1:
        return _predict(data, w, 1, encode)
    if encode:
        packed = _predict(data, w, 3, True)
        return bytes(packed[i] if i >= 0 else 0 for i in _indices(w, h))
    pixels = bytearray(w * h * 3)
    for i, index in enumerate(_indices(w, h)):
        if index >= 0:
            pixels[index] = data[i]
    return _predict(bytes(pixels), w, 3, False)


def decode_qnt(raw: bytes) -> Raster:
    if len(raw) < 48 or raw[:4] != b"QNT\0":
        raise ToolkitError("expected QNT")
    version, size = struct.unpack_from("<II", raw, 4)
    if version == 0:
        size = 48
    x, y, w, h, depth, _, colors, alpha = struct.unpack_from("<8I", raw, 12 if version else 8)
    dimensions(w, h)
    if version > 2 or size < 44 or size + colors + alpha > len(raw) or depth != 24:
        raise ToolkitError("unsupported or truncated QNT")
    limit = ((w + 1) & ~1) * ((h + 1) & ~1) * 3
    end = size + colors
    mask = b""
    if alpha:
        pitch = (w + 1) & ~1
        mask = inflate(raw[end:end + alpha], limit // 3)
        if len(mask) in (pitch * h, limit // 3):
            rows = bytearray(mask[:pitch * h])
            if pitch != w:
                del rows[w::pitch]
            mask = bytes(rows)
        elif len(mask) != w * h:  # older toolkit files used compact rows
            raise ToolkitError("invalid QNT alpha length")
    source = b""
    if colors:
        source = inflate(raw[size:end], limit)
        if len(source) != limit:
            raise ToolkitError("invalid QNT color length")
    return Raster(w, h, 24, _plane(source, w, h, 3, False), x, y, alpha=_plane(mask, w, h, 1, False))


def encode_qnt(image: Raster, *, template: bytes | None = None) -> bytes:
    return _encode_template(image, template, None)


def _encode_template(image: Raster, template: bytes | None, original: Raster | None) -> bytes:
    if image.depth != 24:
        raise ToolkitError("QNT requires RGB24")
    if template is not None and (original if original is not None else decode_qnt(template)) == image:
        return template
    colors = mask = b""
    w, h = image.width, image.height
    if image.pixels:
        colors = zlib.compress(_plane(image.pixels, w, h, 3, True), 9)
    if image.alpha:
        data = _plane(image.alpha, w, h, 1, True)
        pitch = (w + 1) & ~1
        padded = bytearray(pitch * ((h + 1) & ~1))
        for row in range(h):
            padded[row * pitch:row * pitch + w] = data[row * w:row * w + w]
        mask = zlib.compress(padded, 9)
    header = struct.pack("<4s9I8x", b"QNT\0", 0, image.x, image.y, image.width, image.height,
                         24, 1, len(colors), len(mask))
    return header + colors + mask
