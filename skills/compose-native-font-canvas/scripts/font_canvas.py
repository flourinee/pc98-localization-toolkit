#!/usr/bin/env python3
"""Compose native glyphs and pixel art, then slice lossless RGBA or 1bpp tiles."""

from __future__ import annotations

import argparse
import base64
import copy
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
import io
import json
import math
import re
import unicodedata

import pixel_art
from pc98_toolkit.graphics import pack_rows
from pc98_toolkit.graphics import png_bytes as render_png
from pc98_toolkit.io import digest, json_bytes, publish_directory, read_json

RECIPE = "native-font-canvas-recipe-v1"
COMPONENT = "native-font-canvas-component-v1"
ART_RECIPE = "native-font-canvas-recipe-v2"
ART_COMPONENT = "native-font-canvas-component-v2"
MONO_FORMAT = "1bpp-row-major-msb-ink1-tile-major"
ART_FORMAT = "rgba8-row-major-tile-major"
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")


integer = pixel_art.integer


def check_rows(rows, width=None, height=None):
    if not isinstance(rows, list) or not rows:
        raise ValueError("pixel rows must be a nonempty list")
    width = len(rows[0]) if width is None else width
    if width < 1 or (height is not None and len(rows) != height):
        raise ValueError("pixel dimensions mismatch")
    if any(not isinstance(row, str) or len(row) != width or set(row) - {"0", "1"} for row in rows):
        raise ValueError("pixel rows must be equal-width 0/1 strings")


def unpack_rows(raw, width, height):
    stride = (width + 7) // 8
    if len(raw) != stride * height:
        raise ValueError("packed pixel length mismatch")
    result = []
    for start in range(0, len(raw), stride):
        bits = f"{int.from_bytes(raw[start : start + stride], 'big'):0{stride * 8}b}"
        if "1" in bits[width:]:
            raise ValueError("nonzero row padding bits")
        result.append(bits[:width])
    return result


def split_tiles(rows: list[str], tile_width: int, tile_height: int) -> list[bytes]:
    height, width = len(rows), len(rows[0])
    if tile_width < 1 or tile_height < 1 or width % tile_width or height % tile_height:
        raise ValueError("tile geometry does not divide the canvas")
    return [
        pack_rows([row[x : x + tile_width] for row in rows[y : y + tile_height]])
        for y in range(0, height, tile_height)
        for x in range(0, width, tile_width)
    ]


def join_tiles(raw, width, height, tile_width, tile_height):
    if min(width, height, tile_width, tile_height) < 1 or width % tile_width or height % tile_height:
        raise ValueError("invalid tile geometry")
    size = ((tile_width + 7) // 8) * tile_height
    columns, lines = width // tile_width, height // tile_height
    if len(raw) != size * columns * lines:
        raise ValueError("tile stream length mismatch")
    rows = [""] * height
    for index in range(columns * lines):
        tile = unpack_rows(raw[index * size : (index + 1) * size], tile_width, tile_height)
        top = (index // columns) * tile_height
        for y, line in enumerate(tile):
            rows[top + y] += line
    return rows


def png_bytes(rows):
    check_rows(rows)
    return render_png(rows)


def read_png(raw, width, height):
    from PIL import Image

    try:
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as img:
            img.load()
            if img.size != (width, height):
                raise ValueError("unexpected PNG dimensions")
            mono = img.convert("L")
    except OSError as exc:
        raise ValueError("invalid PNG image") from exc
    return ["".join("1" if mono.getpixel((x, y)) == 0 else "0" for x in range(width)) for y in range(height)]


def glyph_hash(glyph):
    return digest(bytes(255 if bit == "1" else 0 for row in glyph["rows"] for bit in row))


def validate_glyph(glyph):
    width = integer(glyph.get("width"), "glyph width", 0, 256)
    height = integer(glyph.get("height"), "glyph height", 0, 256)
    rows = glyph.get("rows")
    if height:
        check_rows(rows, width, height)
    elif rows != []:
        raise ValueError("zero-height glyph must have empty rows")
    bearing = glyph.get("bearing")
    if not isinstance(bearing, list) or len(bearing) != 2:
        raise ValueError("glyph needs its original bearing")
    for value in bearing:
        integer(value, "bearing", -256, 256)
    advance = glyph.get("advance")
    if not isinstance(advance, (float, int)) or isinstance(advance, bool) or not math.isfinite(advance) or advance <= 0:
        raise ValueError("invalid native glyph advance")
    if glyph.get("mask_sha256") != glyph_hash(glyph):
        raise ValueError("source glyph mask hash mismatch")


def compose(entry, glyphs, font_size, *, layer=False):
    if not isinstance(entry.get("id"), str) or not ID.fullmatch(entry["id"]):
        raise ValueError("canvas id must be a safe ASCII identifier")
    text = entry.get("text")
    if (
        not isinstance(text, str)
        or not text
        or any(ch != "\n" and unicodedata.category(ch).startswith("C") for ch in text)
    ):
        raise ValueError("text must be nonempty with no controls other than LF")
    width = integer(entry.get("width"), "width", 1, pixel_art.MAX_SIDE if layer else 2048)
    height = integer(entry.get("height"), "height", 1, pixel_art.MAX_SIDE if layer else 512)
    tw = integer(entry.get("tile_width"), "tile_width", 1, 64)
    th = integer(entry.get("tile_height"), "tile_height", 1, 64)
    if not layer and (width % tw or height % th):
        raise ValueError("canvas must divide into complete tiles")
    line_height = integer(entry.get("line_height", font_size), "line_height", 1, 512)
    advance = entry.get("advance")
    if advance is not None:
        integer(advance, "advance", 1, 256)
    limit = pixel_art.MAX_SIDE if layer else 2048
    offsets = {
        key: integer(entry.get(key, 0), key, -limit, limit)
        for key in ("offset_x", "offset_y", "glyph_offset_x", "glyph_offset_y")
    }
    align, valign = entry.get("align", "center"), entry.get("valign", "center")
    if align not in ("left", "center", "right") or valign not in ("top", "center", "bottom"):
        raise ValueError("invalid alignment")
    overlap_allowed = entry.get("allow_ink_overlap", False)
    if not isinstance(overlap_allowed, bool):
        raise ValueError("allow_ink_overlap must be boolean")
    lines = text.split("\n")
    used_height = len(lines) * line_height
    if used_height > height:
        raise ValueError("line boxes exceed canvas height")
    y_origin = (
        0 if valign == "top" else (height - used_height) // 2 if valign == "center" else height - used_height
    ) + offsets["offset_y"]
    rows = [["0"] * width for _ in range(height)]
    placements, line_layouts, overlaps = [], [], 0
    for line_index, line in enumerate(lines):
        advances = []
        for ch in line:
            if ch not in glyphs:
                raise ValueError(f"missing glyph U+{ord(ch):04X}")
            step = advance if advance is not None else glyphs[ch]["advance"]
            if abs(step - round(step)) > 1e-6:
                raise ValueError("native advance is fractional; supply a verified integer advance")
            advances.append(round(step))
        used_width = sum(advances)
        if used_width > width:
            raise ValueError("line advance exceeds canvas width")
        x_origin = (
            0 if align == "left" else (width - used_width) // 2 if align == "center" else width - used_width
        ) + offsets["offset_x"]
        top = y_origin + line_index * line_height
        line_layouts.append({"line": line_index, "x": x_origin, "y": top, "advance_width": used_width})
        cursor = x_origin
        for ch, step in zip(line, advances, strict=True):
            glyph = glyphs[ch]
            left = cursor + glyph["bearing"][0] + offsets["glyph_offset_x"]
            y_top = top + glyph["bearing"][1] + offsets["glyph_offset_y"]
            ink = 0
            for yy, mask_row in enumerate(glyph["rows"]):
                for xx, value in enumerate(mask_row):
                    if value == "0":
                        continue
                    x, y = left + xx, y_top + yy
                    if not (0 <= x < width and 0 <= y < height):
                        raise ValueError(f"{entry['id']}: ink outside canvas for U+{ord(ch):04X}")
                    if rows[y][x] == "1":
                        overlaps += 1
                        if not overlap_allowed:
                            raise ValueError("glyph ink overlaps; revise advance/line height explicitly")
                    rows[y][x] = "1"
                    ink += 1
            placements.append(
                {
                    "char": ch,
                    "line": line_index,
                    "x": left,
                    "y": y_top,
                    "advance": step,
                    "bearing": glyph["bearing"],
                    "mask_sha256": glyph["mask_sha256"],
                    "ink_pixels": ink,
                }
            )
            cursor += step
    result = ["".join(row) for row in rows]
    ink_lines = [y for y, row in enumerate(result) if "1" in row]
    bounds = (
        [
            min(result[y].index("1") for y in ink_lines),
            ink_lines[0],
            max(result[y].rindex("1") for y in ink_lines) + 1,
            ink_lines[-1] + 1,
        ]
        if ink_lines
        else None
    )
    return result, {"lines": line_layouts, "placements": placements, "ink_bounds": bounds, "overlap_pixels": overlaps}


def load_font(source, recipe_dir, characters):
    from PIL import ImageFont

    path = Path(source["path"])
    if not path.is_absolute():
        path = recipe_dir / path
    path = path.resolve()
    source_hash = digest(path.read_bytes())
    if source_hash.lower() != str(source.get("sha256", "")).lower():
        raise ValueError(f"font hash mismatch: {path.name}")
    size = integer(source.get("size_px"), "size_px", 1, 128)
    mode = source.get("raster_mode", "strict")
    if mode not in ("mono", "strict"):
        raise ValueError("raster_mode must be mono or strict")
    if not source.get("native_size_evidence") or not source.get("license"):
        raise ValueError("font needs native_size_evidence and license/provenance status")
    font = ImageFont.truetype(str(path), size)
    raster = "1" if mode == "mono" else "L"
    missing, _ = font.getmask2(chr(0x10FFFF), mode=raster, anchor="la")
    signature = missing.size, bytes(missing)
    glyphs = {}
    for ch in sorted(characters):
        mask, bearing = font.getmask2(ch, mode=raster, anchor="la")
        raw = bytes(mask)
        width, height = mask.size
        if set(raw) - {0, 255}:
            raise ValueError(f"nonbinary source strike for U+{ord(ch):04X}")
        if ch not in (" ", "\u3000") and ((mask.size, raw) == signature or 255 not in raw):
            raise ValueError(f"missing or empty source glyph U+{ord(ch):04X}")
        rows = ["".join("1" if v else "0" for v in raw[y * width : (y + 1) * width]) for y in range(height)]
        glyph = {
            "width": width,
            "height": height,
            "bearing": list(bearing),
            "advance": float(font.getlength(ch)),
            "rows": rows,
        }
        glyph["mask_sha256"] = glyph_hash(glyph)
        glyphs[ch] = glyph
    return {**source, "path": str(path), "sha256": source_hash, "raster_mode": mode, "glyphs": glyphs}


def validate_entries(entries, art):
    if not isinstance(entries, list) or not entries:
        raise ValueError("expected canvas entries")
    names = set()
    area = 0
    characters: dict[str, set[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not ID.fullmatch(entry["id"]):
            raise ValueError("canvas id must be a safe ASCII identifier")
        name = entry["id"].lower()
        if name in names:
            raise ValueError("duplicate canvas id")
        names.add(name)
        area += integer(entry.get("width"), "width", 1, pixel_art.MAX_PIXELS) * integer(
            entry.get("height"), "height", 1, pixel_art.MAX_PIXELS
        )
        if area > pixel_art.MAX_PIXELS:
            raise ValueError("total canvas pixel budget exceeded")
        if art:
            pixel_art.dimensions(entry)
            for key in ("tile_width", "tile_height"):
                integer(entry.get(key), key, 1, 64)
        elif "layers" in entry or "mono" in entry:
            raise ValueError("pixel layers and mono options require a v2 recipe")
        for layer in pixel_art.layers(entry) if art else [entry]:
            if art and "text" not in layer:
                continue
            if not isinstance(layer.get("font"), str) or not isinstance(layer.get("text"), str):
                raise ValueError("text requires a font and a string")
            characters.setdefault(layer["font"], set()).update(layer["text"].replace("\n", ""))
    return area, characters


def art_tiles(entry, canvas, layout):
    raw = pixel_art.tile_stream(canvas, entry)
    size = entry["tile_width"] * entry["tile_height"] * 4
    item = {
        "recipe": entry,
        "layout": layout,
        "canvas_sha256": digest(canvas.tobytes()),
        "tiles_sha256": digest(raw),
        "tile_sha256": [digest(raw[i : i + size]) for i in range(0, len(raw), size)],
    }
    streams = {f"tiles/{entry['id']}.bin": raw}
    rows = None
    if "mono" in entry:
        rows = pixel_art.mono_rows(canvas, entry)
        tiles = split_tiles(rows, entry["tile_width"], entry["tile_height"])
        mono = b"".join(tiles)
        streams[f"tiles/{entry['id']}.1bpp.bin"] = mono
        item["mono"] = {
            "pixel_format": MONO_FORMAT,
            "tiles_sha256": digest(mono),
            "tile_sha256": [digest(tile) for tile in tiles],
        }
    return item, streams, rows


def verify_art(folder, data, item):
    entry = item["recipe"]
    name = entry["id"]
    canvas, layout = pixel_art.render(entry, data["fonts"], data["images"], compose)
    expected, streams, rows = art_tiles(entry, canvas, layout)
    image = (folder / "canvases" / (name + ".png")).read_bytes()
    expected["png_sha256"] = digest(image)
    if expected != item:
        raise ValueError(f"{name}: layer placement or hash mismatch")
    with pixel_art.open_image(image, png_only=True) as restored:
        if restored.size != canvas.size or restored.tobytes() != canvas.tobytes():
            raise ValueError(f"{name}: RGBA PNG readback mismatch")
    for relative, expected_raw in streams.items():
        raw = (folder / relative).read_bytes()
        if relative.endswith(".1bpp.bin"):
            if join_tiles(raw, len(rows[0]), len(rows), entry["tile_width"], entry["tile_height"]) != rows:
                raise ValueError(f"{name}: mono tile round trip failed")
        elif pixel_art.read_tiles(raw, entry) != canvas.tobytes():
            raise ValueError(f"{name}: RGBA tile round trip failed")
        if raw != expected_raw:
            raise ValueError(f"{relative}: nonzero tile padding")


def verify(component_path):
    path = Path(component_path)
    data = read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("fonts"), dict):
        raise ValueError("invalid component")
    art = data.get("format") == ART_COMPONENT
    if data.get("format") not in (COMPONENT, ART_COMPONENT) or not data.get("entries"):
        raise ValueError("invalid component")
    for font in data["fonts"].values():
        for glyph in font["glyphs"].values():
            validate_glyph(glyph)
    if data.get("pixel_format") != (ART_FORMAT if art else MONO_FORMAT):
        raise ValueError("invalid pixel format")
    pixels, characters = validate_entries([item["recipe"] for item in data["entries"]], art)
    if not characters.keys() <= data["fonts"].keys():
        raise ValueError("entry references an unknown font")
    for item in data["entries"]:
        if art:
            verify_art(path.parent, data, item)
            continue
        entry = item["recipe"]
        name = entry["id"]
        font = data["fonts"][entry["font"]]
        rows, layout = compose(entry, font["glyphs"], font["size_px"])
        if rows != item["rows"] or layout != item["layout"]:
            raise ValueError(f"{name}: source-mask placement mismatch")
        raw = (path.parent / "tiles" / (name + ".bin")).read_bytes()
        if digest(raw) != item["tiles_sha256"]:
            raise ValueError(f"{name}: tile hash mismatch")
        restored = join_tiles(raw, entry["width"], entry["height"], entry["tile_width"], entry["tile_height"])
        if restored != rows or digest(pack_rows(rows)) != item["canvas_sha256"]:
            raise ValueError(f"{name}: tile round trip failed")
        tiles = split_tiles(rows, entry["tile_width"], entry["tile_height"])
        if [digest(tile) for tile in tiles] != item["tile_sha256"]:
            raise ValueError(f"{name}: per-tile hash mismatch")
        image = (path.parent / "canvases" / (name + ".png")).read_bytes()
        if digest(image) != item["png_sha256"] or read_png(image, entry["width"], entry["height"]) != rows:
            raise ValueError(f"{name}: PNG readback mismatch")
    checks = ["tile_reconstruction", "PNG_readback", "hashes"]
    if characters:
        checks[:0] = ["saved_native_masks", "bearing_and_advance"]
    if art:
        checks.append("RGBA_layers")
        if any("mono" in item for item in data["entries"]):
            checks.append("1bpp_conversion")
    return {
        "ok": True,
        "canvases": len(data["entries"]),
        "pixels": pixels,
        "checks": checks,
    }


def build(recipe_path, output):
    from PIL import __version__ as pillow_version

    recipe_path, output = Path(recipe_path).resolve(), Path(output).resolve()
    if output == recipe_path or recipe_path.is_relative_to(output):
        raise ValueError("output must not overwrite recipe")
    recipe = read_json(recipe_path)
    if (
        not isinstance(recipe, dict)
        or recipe.get("format") not in (RECIPE, ART_RECIPE)
        or not isinstance(recipe.get("fonts", {}), dict)
    ):
        raise ValueError("invalid font-canvas recipe")
    art = recipe["format"] == ART_RECIPE
    area, characters = validate_entries(recipe.get("entries"), art)
    fonts = {}
    for name, chars in characters.items():
        if name not in recipe.get("fonts", {}):
            raise ValueError("entry references an unknown font")
        fonts[name] = load_font(recipe["fonts"][name], recipe_path.parent, chars)
        for glyph in fonts[name]["glyphs"].values():
            validate_glyph(glyph)
    component: dict[str, Any] = {
        "format": ART_COMPONENT if art else COMPONENT,
        "pixel_format": ART_FORMAT if art else MONO_FORMAT,
        "pillow_version": pillow_version,
        "recipe_sha256": digest(recipe_path.read_bytes()),
        "fonts": fonts,
        "entries": [],
    }
    files: dict[str, bytes] = {}
    board = []
    sources = {recipe_path, *(Path(font["path"]) for font in fonts.values())}
    if art:
        component["images"], paths = pixel_art.pin_images(recipe["entries"], recipe_path.parent)
        sources.update(paths)
    for entry in recipe["entries"]:
        name = entry["id"]
        if art:
            canvas, layout = pixel_art.render(entry, fonts, component["images"], compose)
            item, streams, _ = art_tiles(entry, canvas, layout)
            buffer = io.BytesIO()
            canvas.save(buffer, format="PNG")
            image = buffer.getvalue()
            item["png_sha256"] = digest(image)
            component["entries"].append(item)
            files.update(streams)
            files[f"canvases/{name}.png"] = image
            board.append(
                {
                    **{k: entry[k] for k in pixel_art.GEOMETRY},
                    "layout": layout,
                    "rgba_base64": base64.b64encode(canvas.tobytes()).decode("ascii"),
                    "mono": entry.get("mono"),
                }
            )
            continue
        font = fonts[entry["font"]]
        rows, layout = compose(entry, font["glyphs"], font["size_px"])
        board.append(
            {
                **entry,
                "rows": rows,
                "layout": layout,
                "size_px": font["size_px"],
                "license": font["license"],
                "native_size_evidence": font["native_size_evidence"],
            }
        )
        tiles = split_tiles(rows, entry["tile_width"], entry["tile_height"])
        raw, image = b"".join(tiles), png_bytes(rows)
        files[f"canvases/{name}.png"], files[f"tiles/{name}.bin"] = image, raw
        component["entries"].append(
            {
                "recipe": entry,
                "rows": rows,
                "layout": layout,
                "canvas_sha256": digest(pack_rows(rows)),
                "tiles_sha256": digest(raw),
                "tile_sha256": [digest(tile) for tile in tiles],
                "png_sha256": digest(image),
            }
        )
    template = (Path(__file__).resolve().parents[1] / "assets/canvas-board.html").read_text(encoding="utf-8")
    if template.count("__CANVAS_DATA__") != 1:
        raise ValueError("invalid board template")
    embedded = json.dumps(board, ensure_ascii=True).replace("<", "\\u003c")
    files["board.html"] = template.replace("__CANVAS_DATA__", embedded).encode("utf-8")
    files["component.json"] = json_bytes(component)
    frozen = copy.deepcopy(recipe)
    for name, font in fonts.items():
        frozen["fonts"][name]["path"] = font["path"]
    files["recipe.json"] = json_bytes(frozen)
    if any((output / name).resolve() in sources for name in files):
        raise ValueError("canvas output overlaps a source file")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "component"
        for relative, content in files.items():
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        publish_directory(stage, output, replace=True)
    return {"ok": True, "canvases": len(board), "pixels": area}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("build")
    create.add_argument("--recipe", type=Path, required=True)
    create.add_argument("--out", type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("--component", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = build(args.recipe, args.out) if args.command == "build" else verify(args.component)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
