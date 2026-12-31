# SPDX-License-Identifier: GPL-2.0-only
"""Independent 4-plane VSP rectangles. X coordinates in the API are pixels."""

import struct
from itertools import groupby

from ..errors import ToolkitError
from . import pms
from .raster import Raster, Stream, transform


def _column(src: Stream, height: int, prior: list[bytearray], current: list[bytearray]) -> bytearray:
    out = bytearray()
    invert = False
    while len(out) < height:
        op = src.byte()
        if op == 6:
            invert = True
            continue
        if op <= 5:
            n = (src.byte() + 1) * (2 if op == 2 else 1)
            if n > height - len(out):
                raise ToolkitError("VSP run crosses column")
            if op in (1, 2):
                out += src.take(op) * (n // op)
            else:
                columns, index = (prior, len(current)) if op == 0 else (current, op - 3)
                if index >= len(columns):
                    raise ToolkitError("VSP copy requires external decoder state")
                run = columns[index][len(out) : len(out) + n]
                out += bytes(v ^ 255 for v in run) if invert and op else run
        else:
            out.append(src.byte() if op == 7 else op)
        invert = False
    return out


def decode_vsp(raw: bytes) -> Raster:
    src = Stream(raw)
    x, y, right, bottom, flag, bank = struct.unpack("<4HBB", src.take(10))
    if flag == 1:
        # System 2/3 PMS8 uses inclusive pixel coordinates, not VSP cell edges.
        if bank or not (x <= right < 640 and y <= bottom < 480) or any(raw[12:32]):
            raise ToolkitError("unsupported PMS8 wrapper")
        w, h = right - x + 1, bottom - y + 1
        return Raster(w, h, 8, pms._decode(raw[800:], w, h, 1), x, y, raw[32:800])
    if flag or not (x < right <= 80 and y < bottom <= 480):
        raise ToolkitError("unsupported VSP format or geometry")
    palette = bytearray()
    for blue, red, green in struct.iter_unpack("BBB", src.take(48)):
        if max(red, green, blue) > 15:
            raise ToolkitError("invalid VSP palette")
        palette.extend((red * 17, green * 17, blue * 17))
    width, height = (right - x) * 8, bottom - y
    decoded = transform("vsp_decode", raw[src.pos :], width, height)
    if decoded is not None:
        return Raster(width, height, 4, decoded, x * 8, y, bytes(palette), bank=bank)
    pixels = bytearray(width * height)
    prior = [bytearray(height) for _ in range(4)]
    for col in range(right - x):
        current: list[bytearray] = []
        for plane in range(4):
            data = _column(src, height, prior, current)
            current.append(data)
            for row, value in enumerate(data):
                start = row * width + 8 * col
                for bit in range(8):
                    pixels[start + bit] |= ((value >> (7 - bit)) & 1) << plane
        prior = current
    return Raster(width, height, 4, bytes(pixels), x * 8, y, bytes(palette), bank=bank)


def encode_vsp(image: Raster, *, template: bytes | None = None) -> bytes:
    return _encode_template(image, template, None)


def _encode_template(image: Raster, template: bytes | None, original: Raster | None) -> bytes:
    if template is not None and image.depth == 8:
        original = original if original is not None else decode_vsp(template)
        if original.depth != 8 or image.x + image.width > 640 or image.y + image.height > 480:
            raise ToolkitError("expected a compatible PMS8 wrapper")
        if original == image:
            return template
        header = struct.pack("<4H", image.x, image.y, image.x + image.width - 1, image.y + image.height - 1)
        return header + template[8:32] + image.palette + pms._encode(image.pixels, image.width, 1)
    if (
        image.depth != 4
        or image.x % 8
        or image.width % 8
        or image.x + image.width > 640
        or image.y + image.height > 480
    ):
        raise ToolkitError("unsupported VSP geometry or pixel format")
    if template is not None and (original if original is not None else decode_vsp(template)) == image:
        return template
    out = bytearray(
        struct.pack("<4HBB", image.x // 8, image.y, (image.x + image.width) // 8, image.y + image.height, 0, image.bank)
    )
    for r, g, b in struct.iter_unpack("BBB", image.palette):
        out.extend((b // 17, r // 17, g // 17))
    encoded = transform("vsp_encode", image.pixels, image.width, image.height)
    if encoded is not None:
        return bytes(out) + encoded
    prior = [bytes(image.height)] * 4
    for x in range(0, image.width, 8):
        current: list[bytes] = []
        for plane in range(4):
            column = bytes(
                sum(((image.pixels[p + bit] >> plane) & 1) << (7 - bit) for bit in range(8))
                for p in range(x, len(image.pixels), image.width)
            )
            copies = [prior[plane], *current]
            current.append(column)
            if len(column) >= 2 and column in copies:
                op = (0, 3, 4, 5)[copies.index(column)]
                for pos in range(0, len(column), 256):
                    out.extend((op, min(256, len(column) - pos) - 1))
                continue
            if len(column) >= 6 and column[0] != column[1] and column == column[:2] * (len(column) // 2):
                out.extend((2, len(column) // 2 - 1, *column[:2]))
                continue
            for value, group in groupby(column):
                left = sum(1 for _ in group)
                while left:
                    length = min(256, left)
                    if length >= 3:
                        out.extend((1, length - 1, value))
                    else:
                        out += (bytes((7, value)) if value < 8 else bytes((value,))) * length
                    left -= length
        prior = current
    return bytes(out)
