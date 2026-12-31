# SPDX-License-Identifier: GPL-2.0-only
"""PMS v1/v2 indexed/RGB565 images. Keep native RGB565 words and optional 8-bit alpha."""

import struct

from ..errors import ToolkitError
from .raster import Raster, Stream, dimensions, transform


def _decode(raw: bytes, w: int, h: int, stride: int, *, alpha: bool = False) -> bytes:
    decoded = transform("pms_decode", raw, w, h, stride, automatic=stride == 2 or alpha)
    if decoded is not None:
        return decoded
    src = Stream(raw)
    out = bytearray()
    line = w * stride
    for row in range(h):
        end = (row + 1) * line
        while len(out) < end:
            op = src.byte()
            if op < 248:
                run = bytes((op,)) + src.take(stride - 1)
            elif op >= 254:
                count = src.byte() + 4 - stride
                prior = 256 - op
                if row < prior:
                    raise ToolkitError("PMS row copy underflow")
                start = len(out) - line * prior
                if len(out) + count * stride > end:
                    raise ToolkitError("PMS row copy overflow")
                run = bytes(out[start : start + count * stride])
            elif op in (252, 253):
                units = 254 - op
                count = src.byte() + 6 - units - stride
                run = src.take(units * stride) * count
            elif stride == 2 and op in (250, 251):
                index = len(out) - line + (2 if op == 250 else -2)
                if not row or not (row - 1) * line <= index < row * line:
                    raise ToolkitError("PMS diagonal copy outside previous row")
                run = bytes(out[index : index + 2])
            elif stride == 2 and op == 249:
                count, base = src.byte() + 1, src.byte()
                shared = ((base & 7) << 2) | ((base & 224) << 8) | ((base & 24) << 6)
                run = b"".join(
                    (shared | (v & 3) | ((v & 192) << 5) | ((v & 60) << 3)).to_bytes(2, "little")
                    for v in src.take(count)
                )
            else:
                run = src.take(stride)
            if len(out) + len(run) > end:
                raise ToolkitError("PMS run crosses a row")
            out += run
    return bytes(out)


def decode_pms(raw: bytes) -> Raster:
    if len(raw) < 48 or raw[:4] not in (b"PM\1\0", b"PM\2\0"):
        raise ToolkitError("expected PMS v1 or v2")
    size, depth, alpha_depth = struct.unpack_from("<HBB", raw, 4)
    x, y, w, h, start, aux = struct.unpack_from("<6I", raw, 16)
    dimensions(w, h)
    comment = struct.unpack_from("<I", raw, 40)[0]
    if comment:
        if comment >= len(raw):
            raise ToolkitError("invalid PMS comment offset")
        raw = raw[:comment]
    minimum = 48 if raw[2] == 1 else 64
    if not (minimum <= size <= start < len(raw)) or depth not in (8, 16):
        raise ToolkitError("invalid PMS header or pixel depth")
    if depth == 8:
        if alpha_depth or aux < size or aux + 768 > len(raw) or aux <= start < aux + 768:
            raise ToolkitError("invalid PMS palette or data offset")
        data = _decode(raw[start:aux] if start < aux else raw[start:], w, h, 1)
        return Raster(w, h, 8, data, x, y, raw[aux : aux + 768])
    if alpha_depth != (8 if aux else 0) or (aux and not start < aux < len(raw)):
        raise ToolkitError("invalid PMS alpha offset or depth")
    color = _decode(raw[start : aux or None], w, h, 2)
    alpha = _decode(raw[aux:], w, h, 1, alpha=True) if aux else b""
    return Raster(w, h, 16, color, x, y, alpha=alpha)


def _encode(data: bytes, w: int, stride: int, *, alpha: bool = False) -> bytes:
    if not data:
        return b""
    encoded = transform("pms_encode", data, w, len(data) // (w * stride), stride, automatic=stride == 2 or alpha)
    if encoded is not None:
        return encoded
    out = bytearray()
    line = w * stride
    for row in range(0, len(data), line):
        end = row + line
        pos = row
        while pos < end:
            # Copy matching spans before emitting literals or one/two-word runs.
            for prior in range(1, min(2, row // line) + 1):
                bias = 4 - stride
                start = pos - prior * line
                n = 0
                limit = min((end - pos) // stride, bias + 255)
                while n < limit and data.startswith(
                    data[pos + n * stride : pos + (n + 1) * stride], start + n * stride
                ):
                    n += 1
                if n >= bias:
                    out.extend((256 - prior, n - bias))
                    pos += n * stride
                    break
            else:
                for words in (1, 2):
                    size = words * stride
                    unit = data[pos : pos + size]
                    bias = 6 - words - stride
                    n = 1
                    limit = min((end - pos) // size, bias + 255)
                    while n < limit and data.startswith(unit, pos + n * size):
                        n += 1
                    if n >= bias:
                        out.extend((254 - words, n - bias))
                        out += unit
                        pos += n * size
                        break
                else:
                    if data[pos] >= 248:
                        out.append(248)
                    out += data[pos : pos + stride]
                    pos += stride
    return bytes(out)


def encode_pms(image: Raster, *, template: bytes | None = None) -> bytes:
    return _encode_template(image, template, None)


def _encode_template(image: Raster, template: bytes | None, original: Raster | None) -> bytes:
    """Preserve template metadata and trailing comments. New images default to v1."""
    if image.depth not in (8, 16):
        raise ToolkitError("PMS requires indexed8 or RGB565")
    header = bytearray(48)
    struct.pack_into("<2sHH4xH", header, 0, b"PM", 1, 48, 65535)
    comment = b""
    if template is not None:
        if (original if original is not None else decode_pms(template)) == image:
            return template
        size = struct.unpack_from("<H", template, 4)[0]
        header = bytearray(template[:size])
        offset = struct.unpack_from("<I", template, 40)[0]
        if offset:
            comment = template[offset:]
    color = _encode(image.pixels, image.width, image.depth // 8)
    alpha = _encode(image.alpha, image.width, 1, alpha=True)
    start = len(header) + len(image.palette)
    aux = len(header) if image.palette else start + len(color) if alpha else 0
    struct.pack_into("<BB", header, 6, image.depth, 8 if alpha else 0)
    struct.pack_into(
        "<7I",
        header,
        16,
        image.x,
        image.y,
        image.width,
        image.height,
        start,
        aux,
        start + len(color) + len(alpha) if comment else 0,
    )
    return bytes(header) + image.palette + color + alpha + comment
