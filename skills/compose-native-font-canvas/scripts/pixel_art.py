# SPDX-License-Identifier: GPL-2.0-only
"""Lossless RGBA layers and padded, tile-major storage for FontCanvas v2."""

from __future__ import annotations

import base64
import io
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pc98_toolkit.graphics import pack_rows
from pc98_toolkit.io import digest
from PIL import Image

MAX_SIDE = 4096
MAX_PIXELS = 16_777_216
GEOMETRY = ("id", "width", "height", "tile_width", "tile_height")


def integer(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name}: expected integer {low}..{high}")
    return value


def dimensions(source):
    return tuple(integer(source.get(key), key, 1, MAX_SIDE) for key in ("width", "height"))


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[\da-fA-F]{6}(?:[\da-fA-F]{2})?", value, re.ASCII):
        raise ValueError("color must be #RRGGBB or #RRGGBBAA")
    return bytes.fromhex(value[1:] + ("ff" if len(value) == 7 else ""))


def decode(value):
    if not isinstance(value, str):
        raise ValueError("expected base64 string")
    return base64.b64decode(value, validate=True)


def open_image(raw, *, png_only=False):
    # Check geometry before decoding. Pillow reduces 16-bit RGB PNGs to 8-bit on load.
    formats = ["PNG"] if png_only else ["PNG", "BMP", "GIF", "WEBP"]
    with Image.open(io.BytesIO(raw), formats=formats) as src:
        if max(src.size) > MAX_SIDE or getattr(src, "n_frames", 1) != 1:
            raise ValueError(f"expected one static image up to {MAX_SIDE} px per side")
        if src.format == "PNG" and raw[24] == 16:
            raise ValueError("16-bit PNG requires explicit conversion to 8-bit channels")
        return src.convert("RGBA")


def pin_images(entries: Iterable[dict[str, Any]], directory: Path) -> tuple[dict[str, str], set[Path]]:
    """Freeze paths and pin exact source bytes. Verification never follows embedded paths."""
    sources: dict[str, str] = {}
    paths = set()
    for entry in entries:
        for layer in entry["layers"]:
            if "image" not in layer:
                continue
            if not isinstance(layer["image"], str) or not layer["image"]:
                raise ValueError("image must be a file path")
            path = (directory / layer["image"]).resolve()
            raw = path.read_bytes()
            sha = digest(raw)
            if str(layer.get("sha256", sha)).lower() != sha:
                raise ValueError(f"image hash mismatch: {path.name}")
            layer.update(image=str(path), sha256=sha)
            paths.add(path)
            if sha not in sources:
                sources[sha] = base64.b64encode(raw).decode("ascii")
    return sources, paths


def matrix(layer):
    rows = layer["rows"]
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], str):
        raise ValueError("rows must be a nonempty string matrix")
    width, height = len(rows[0]), len(rows)
    if not width or max(width, height) > MAX_SIDE or any(not isinstance(r, str) or len(r) != width for r in rows):
        raise ValueError("invalid matrix dimensions or unequal rows")
    palette = layer.get("palette", {"0": "#00000000", "1": "#000000"})
    if not isinstance(palette, dict) or any(len(k) != 1 for k in palette):
        raise ValueError("palette keys must be single characters")
    colors = {k: color(v) for k, v in palette.items()}
    try:
        pixels = b"".join(b"".join(colors[k] for k in row) for row in rows)
    except KeyError as exc:
        raise ValueError(f"unknown palette key {exc}") from exc
    return Image.frombytes("RGBA", (width, height), pixels)


def raster(layer, sources):
    if "image" in layer:
        sha = layer.get("sha256")
        if not isinstance(sha, str) or sha not in sources:
            raise ValueError("missing image source")
        raw = decode(sources[sha])
        if digest(raw) != sha:
            raise ValueError("image source hash mismatch")
        return open_image(raw)
    if "rows" in layer:
        return matrix(layer)
    size = dimensions(layer)
    pixels = decode(layer["rgba_base64"])
    if len(pixels) != size[0] * size[1] * 4:
        raise ValueError("RGBA byte length mismatch")
    return Image.frombytes("RGBA", size, pixels)


def layers(entry):
    items = entry.get("layers")
    if not isinstance(items, list) or not items:
        raise ValueError("v2 requires a nonempty layers array")
    for layer in items:
        if not isinstance(layer, dict) or len({"image", "rgba_base64", "rows", "text"} & layer.keys()) != 1:
            raise ValueError("each layer needs exactly one image, rgba_base64, rows or text")
        if "text" in layer and ("x" in layer or "y" in layer):
            raise ValueError("text uses align/valign and offset_x/offset_y for positioning")
    return items


def render(entry, fonts, sources, compose):
    canvas = Image.new("RGBA", dimensions(entry))
    placements = []
    for index, layer in enumerate(layers(entry)):
        if "text" in layer:
            font = fonts[layer["font"]]
            spec = {**layer, **{k: entry[k] for k in GEOMETRY}}
            rows, layout = compose(spec, font["glyphs"], font["size_px"], layer=True)
            mask = Image.frombytes("1", canvas.size, pack_rows(rows))
            tile = Image.new("RGBA", canvas.size)
            tile.paste(tuple(color(layer.get("color", "#000000"))), mask=mask)
            placements.append(layout)
            x = y = 0
        else:
            tile = raster(layer, sources)
            x = integer(layer.get("x", 0), "x", 0, canvas.width)
            y = integer(layer.get("y", 0), "y", 0, canvas.height)
            if x + tile.width > canvas.width or y + tile.height > canvas.height:
                raise ValueError(f"{entry['id']}: layer outside canvas")
            placements.append(
                {"x": x, "y": y, "width": tile.width, "height": tile.height, "rgba_sha256": digest(tile.tobytes())}
            )
        # A plain copy preserves even the RGB bytes under fully transparent pixels.
        if index == 0:
            canvas.paste(tile, (x, y))
        else:
            canvas.alpha_composite(tile, dest=(x, y))
    return canvas, placements


def tile_boxes(entry):
    tw, th = entry["tile_width"], entry["tile_height"]
    for y in range(0, entry["height"], th):
        for x in range(0, entry["width"], tw):
            yield x, y, x + tw, y + th


def tile_stream(canvas, entry):
    # Pillow fills the part outside the image with transparent black.
    output = io.BytesIO()
    for box in tile_boxes(entry):
        output.write(canvas.crop(box).tobytes())
    return output.getvalue()


def read_tiles(raw, entry):
    tw, th = entry["tile_width"], entry["tile_height"]
    stride = tw * th * 4
    canvas = Image.new("RGBA", dimensions(entry))
    offset = 0
    for box in tile_boxes(entry):
        tile = Image.frombytes("RGBA", (tw, th), raw[offset : offset + stride])
        canvas.paste(tile, box)
        offset += stride
    if len(raw) != offset:
        raise ValueError("RGBA tile length mismatch")
    return canvas.tobytes()


def mono_rows(canvas, entry):
    settings = entry["mono"]
    if not isinstance(settings, dict) or settings.keys() - {"threshold", "min_alpha", "invert"}:
        raise ValueError("invalid mono settings")
    threshold = integer(settings.get("threshold", 127), "threshold", 0, 255)
    alpha = integer(settings.get("min_alpha", 1), "min_alpha", 1, 255)
    invert = settings.get("invert", False)
    if not isinstance(invert, bool):
        raise ValueError("invert must be boolean")
    tw, th = entry["tile_width"], entry["tile_height"]
    width = ((canvas.width + tw - 1) // tw) * tw
    pixels = canvas.tobytes()
    rows = []
    for start in range(0, len(pixels), canvas.width * 4):
        row = pixels[start : start + canvas.width * 4]
        bits = "".join(
            "1" if a >= alpha and ((299 * r + 587 * g + 114 * b <= 1000 * threshold) != invert) else "0"
            for r, g, b, a in zip(row[::4], row[1::4], row[2::4], row[3::4], strict=True)
        )
        rows.append(bits.ljust(width, "0"))
    return rows + ["0" * width] * (-canvas.height % th)
