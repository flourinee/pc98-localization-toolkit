#!/usr/bin/env python3
"""Compose native glyph masks before slicing engine-neutral 1bpp tiles."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import unicodedata
import zlib

RECIPE = "native-font-canvas-recipe-v1"
COMPONENT = "native-font-canvas-component-v1"
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name}: expected integer {low}..{high}")
    return value


def check_rows(rows, width=None, height=None):
    if not isinstance(rows, list) or not rows:
        raise ValueError("pixel rows must be a nonempty list")
    width = len(rows[0]) if width is None else width
    if width < 1 or (height is not None and len(rows) != height):
        raise ValueError("pixel dimensions mismatch")
    if any(not isinstance(row, str) or len(row) != width or set(row) - {"0", "1"} for row in rows):
        raise ValueError("pixel rows must be equal-width 0/1 strings")


def pack_rows(rows: list[str]) -> bytes:
    """Pack established equal-width binary rows; external readers use check_rows."""
    width = len(rows[0]); stride = (width + 7) // 8
    return b"".join(int(row.ljust(stride * 8, "0"), 2).to_bytes(stride, "big") for row in rows)


def unpack_rows(raw, width, height):
    stride = (width + 7) // 8
    if len(raw) != stride * height:
        raise ValueError("packed pixel length mismatch")
    result = []
    for start in range(0, len(raw), stride):
        bits = f"{int.from_bytes(raw[start:start+stride], 'big'):0{stride*8}b}"
        if "1" in bits[width:]:
            raise ValueError("nonzero row padding bits")
        result.append(bits[:width])
    return result


def split_tiles(rows: list[str], tile_width: int, tile_height: int) -> list[bytes]:
    """Slice a validated canvas into complete engine tiles."""
    height, width = len(rows), len(rows[0])
    if tile_width < 1 or tile_height < 1 or width % tile_width or height % tile_height:
        raise ValueError("tile geometry does not divide the canvas")
    return [pack_rows([row[x:x+tile_width] for row in rows[y:y+tile_height]])
            for y in range(0, height, tile_height) for x in range(0, width, tile_width)]


def join_tiles(raw, width, height, tile_width, tile_height):
    if min(width, height, tile_width, tile_height) < 1 or width % tile_width or height % tile_height:
        raise ValueError("invalid tile geometry")
    size = ((tile_width + 7) // 8) * tile_height
    columns, lines = width // tile_width, height // tile_height
    if len(raw) != size * columns * lines:
        raise ValueError("tile stream length mismatch")
    rows = [""] * height
    for index in range(columns * lines):
        tile = unpack_rows(raw[index*size:(index+1)*size], tile_width, tile_height)
        top = (index // columns) * tile_height
        for y, line in enumerate(tile):
            rows[top+y] += line
    return rows


def png_bytes(rows):
    check_rows(rows)
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    invert = str.maketrans("01", "10")
    scan = b"".join(b"\0" + pack_rows([row.translate(invert)]) for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", len(rows[0]), len(rows), 1, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(scan, 9)) + chunk(b"IEND", b""))


def read_png(raw, width, height):
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid PNG signature")
    cursor, encoded, kinds = 8, bytearray(), []
    while cursor < len(raw):
        if cursor + 12 > len(raw):
            raise ValueError("truncated PNG chunk")
        length = struct.unpack_from(">I", raw, cursor)[0]
        kind = raw[cursor+4:cursor+8]; data = raw[cursor+8:cursor+8+length]
        end = cursor + 12 + length
        if end > len(raw) or zlib.crc32(kind + data) != struct.unpack_from(">I", raw, end-4)[0]:
            raise ValueError("PNG chunk length/CRC mismatch")
        kinds.append(kind)
        if kind == b"IHDR" and data != struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0):
            raise ValueError("unexpected PNG format or dimensions")
        if kind == b"IDAT": encoded.extend(data)
        if kind == b"IEND" and (data or end != len(raw)):
            raise ValueError("PNG trailing data")
        cursor = end
    if kinds != [b"IHDR", b"IDAT", b"IEND"]:
        raise ValueError("expected canonical canvas PNG chunks")
    stride = (width + 7) // 8
    decoder = zlib.decompressobj()
    scan = decoder.decompress(bytes(encoded), (stride + 1) * height + 1)
    if len(scan) != (stride + 1) * height or not decoder.eof or decoder.unused_data:
        raise ValueError("PNG scanline length mismatch")
    rows = []
    for y in range(height):
        start = y * (stride + 1)
        if scan[start] != 0: raise ValueError("unsupported PNG row filter")
        row = unpack_rows(scan[start+1:start+1+stride], width, 1)[0]
        rows.append(row.translate(str.maketrans("01", "10")))
    return rows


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
    for value in bearing: integer(value, "bearing", -256, 256)
    advance = glyph.get("advance")
    if type(advance) not in (float, int) or not math.isfinite(advance) or advance <= 0:
        raise ValueError("invalid native glyph advance")
    if glyph.get("mask_sha256") != glyph_hash(glyph):
        raise ValueError("source glyph mask hash mismatch")


def compose(entry, glyphs, font_size):
    if not isinstance(entry.get("id"), str) or not ID.fullmatch(entry["id"]):
        raise ValueError("canvas id must be a safe ASCII identifier")
    text = entry.get("text")
    if not isinstance(text, str) or not text or any(ch != "\n" and unicodedata.category(ch).startswith("C") for ch in text):
        raise ValueError("text must be nonempty with no controls other than LF")
    width = integer(entry.get("width"), "width", 1, 2048)
    height = integer(entry.get("height"), "height", 1, 512)
    tw = integer(entry.get("tile_width"), "tile_width", 1, 64)
    th = integer(entry.get("tile_height"), "tile_height", 1, 64)
    if width % tw or height % th: raise ValueError("canvas must divide into complete tiles")
    line_height = integer(entry.get("line_height", font_size), "line_height", 1, 512)
    advance = entry.get("advance")
    if advance is not None: integer(advance, "advance", 1, 256)
    offsets = {key: integer(entry.get(key, 0), key, -2048, 2048)
               for key in ("offset_x", "offset_y", "glyph_offset_x", "glyph_offset_y")}
    align, valign = entry.get("align", "center"), entry.get("valign", "center")
    if align not in ("left", "center", "right") or valign not in ("top", "center", "bottom"):
        raise ValueError("invalid alignment")
    overlap_allowed = entry.get("allow_ink_overlap", False)
    if type(overlap_allowed) is not bool: raise ValueError("allow_ink_overlap must be boolean")
    lines = text.split("\n"); used_height = len(lines) * line_height
    if used_height > height: raise ValueError("line boxes exceed canvas height")
    y_origin = (0 if valign == "top" else (height-used_height)//2 if valign == "center" else height-used_height) + offsets["offset_y"]
    rows = [["0"] * width for _ in range(height)]
    placements, line_layouts, overlaps = [], [], 0
    for line_index, line in enumerate(lines):
        advances = []
        for ch in line:
            if ch not in glyphs: raise ValueError(f"missing glyph U+{ord(ch):04X}")
            # Glyph providers establish shape, native pixels and source hashes.
            step = advance if advance is not None else glyphs[ch]["advance"]
            if abs(step-round(step)) > 1e-6: raise ValueError("native advance is fractional; supply a verified integer advance")
            advances.append(round(step))
        used_width = sum(advances)
        if used_width > width: raise ValueError("line advance exceeds canvas width")
        x_origin = (0 if align == "left" else (width-used_width)//2 if align == "center" else width-used_width) + offsets["offset_x"]
        top = y_origin + line_index * line_height
        line_layouts.append({"line": line_index, "x": x_origin, "y": top, "advance_width": used_width})
        cursor = x_origin
        for ch, step in zip(line, advances):
            glyph = glyphs[ch]
            left = cursor + glyph["bearing"][0] + offsets["glyph_offset_x"]
            y_top = top + glyph["bearing"][1] + offsets["glyph_offset_y"]
            ink = 0
            for yy, mask_row in enumerate(glyph["rows"]):
                for xx, value in enumerate(mask_row):
                    if value == "0": continue
                    x, y = left + xx, y_top + yy
                    if not (0 <= x < width and 0 <= y < height):
                        raise ValueError(f"{entry['id']}: ink outside canvas for U+{ord(ch):04X}")
                    if rows[y][x] == "1":
                        overlaps += 1
                        if not overlap_allowed: raise ValueError("glyph ink overlaps; revise advance/line height explicitly")
                    rows[y][x] = "1"; ink += 1
            placements.append({"char": ch, "line": line_index, "x": left, "y": y_top, "advance": step,
                               "bearing": glyph["bearing"], "mask_sha256": glyph["mask_sha256"], "ink_pixels": ink})
            cursor += step
    result = ["".join(row) for row in rows]
    black = [(x, y) for y, row in enumerate(result) for x, bit in enumerate(row) if bit == "1"]
    bounds = [min(x for x,y in black), min(y for x,y in black), max(x for x,y in black)+1, max(y for x,y in black)+1] if black else None
    return result, {"lines": line_layouts, "placements": placements, "ink_bounds": bounds, "overlap_pixels": overlaps}


def load_font(source, recipe_dir, characters):
    from PIL import ImageFont
    path = Path(source["path"])
    if not path.is_absolute(): path = recipe_dir / path
    path = path.resolve(); source_hash = digest(path.read_bytes())
    if source_hash.lower() != str(source.get("sha256", "")).lower(): raise ValueError(f"font hash mismatch: {path.name}")
    size = integer(source.get("size_px"), "size_px", 1, 128)
    mode = source.get("raster_mode", "strict")
    if mode not in ("mono", "strict"): raise ValueError("raster_mode must be mono or strict")
    if not source.get("native_size_evidence") or not source.get("license"):
        raise ValueError("font needs native_size_evidence and license/provenance status")
    font = ImageFont.truetype(str(path), size)
    raster = "1" if mode == "mono" else "L"
    missing, _ = font.getmask2(chr(0x10FFFF), mode=raster, anchor="la")
    signature = missing.size, bytes(missing)
    glyphs = {}
    for ch in sorted(characters):
        mask, bearing = font.getmask2(ch, mode=raster, anchor="la")
        raw = bytes(mask); width, height = mask.size
        if set(raw) - {0, 255}: raise ValueError(f"nonbinary source strike for U+{ord(ch):04X}")
        if ch not in (" ", "\u3000") and ((mask.size, raw) == signature or 255 not in raw):
            raise ValueError(f"missing or empty source glyph U+{ord(ch):04X}")
        rows = ["".join("1" if v else "0" for v in raw[y*width:(y+1)*width]) for y in range(height)]
        glyph = {"width": width, "height": height, "bearing": list(bearing), "advance": float(font.getlength(ch)), "rows": rows}
        glyph["mask_sha256"] = glyph_hash(glyph); validate_glyph(glyph); glyphs[ch] = glyph
    return {**source, "path": str(path), "sha256": source_hash, "raster_mode": mode, "glyphs": glyphs}


def verify(component_path):
    path = Path(component_path); data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != COMPONENT or not data.get("entries"): raise ValueError("invalid component")
    names = set(); pixels = 0
    for item in data["entries"]:
        entry = item["recipe"]; name = entry["id"]
        if name.lower() in names: raise ValueError("duplicate canvas id")
        names.add(name.lower()); font = data["fonts"][entry["font"]]
        rows, layout = compose(entry, font["glyphs"], font["size_px"])
        if rows != item["rows"] or layout != item["layout"]: raise ValueError(f"{name}: source-mask placement mismatch")
        raw = (path.parent / "tiles" / (name + ".bin")).read_bytes()
        if digest(raw) != item["tiles_sha256"]: raise ValueError(f"{name}: tile hash mismatch")
        restored = join_tiles(raw, entry["width"], entry["height"], entry["tile_width"], entry["tile_height"])
        if restored != rows or digest(pack_rows(rows)) != item["canvas_sha256"]: raise ValueError(f"{name}: tile round trip failed")
        tiles = split_tiles(rows, entry["tile_width"], entry["tile_height"])
        if [digest(tile) for tile in tiles] != item["tile_sha256"]: raise ValueError(f"{name}: per-tile hash mismatch")
        image = (path.parent / "canvases" / (name + ".png")).read_bytes()
        if digest(image) != item["png_sha256"] or read_png(image, entry["width"], entry["height"]) != rows:
            raise ValueError(f"{name}: PNG readback mismatch")
        pixels += entry["width"] * entry["height"]
    return {"ok": True, "canvases": len(names), "pixels": pixels,
            "checks": ["saved_native_masks", "bearing_and_advance", "tile_reconstruction", "PNG_readback", "hashes"],
            "scope": "Neutral component verification; source-font authentication and game runtime are separate."}


def build(recipe_path, output):
    from PIL import __version__ as pillow_version
    recipe_path, output = Path(recipe_path).resolve(), Path(output).resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())): raise ValueError("output directory must be absent or empty")
    recipe = json.loads(recipe_path.read_text(encoding="utf-8-sig"))
    if recipe.get("format") != RECIPE or not isinstance(recipe.get("fonts"), dict) or not recipe.get("entries"):
        raise ValueError("invalid font-canvas recipe")
    fonts = {}
    for name, source in recipe["fonts"].items():
        characters = {ch for entry in recipe["entries"] if entry["font"] == name for ch in entry["text"] if ch != "\n"}
        if characters: fonts[name] = load_font(source, recipe_path.parent, characters)
    component = {"format": COMPONENT, "pixel_format": "1bpp-row-major-msb-ink1-tile-major", "pillow_version": pillow_version,
                 "recipe_sha256": digest(recipe_path.read_bytes()), "fonts": fonts, "entries": []}
    files = {}; names = set(); area = 0
    for entry in recipe["entries"]:
        if entry["font"] not in fonts: raise ValueError("entry references an unknown font")
        font = fonts[entry["font"]]
        rows, layout = compose(entry, font["glyphs"], font["size_px"])
        name = entry["id"]
        if name.lower() in names: raise ValueError("duplicate canvas id")
        names.add(name.lower()); area += entry["width"] * entry["height"]
        if area > 16777216: raise ValueError("total canvas pixel budget exceeded")
        tiles = split_tiles(rows, entry["tile_width"], entry["tile_height"])
        raw, image = b"".join(tiles), png_bytes(rows)
        if join_tiles(raw, entry["width"], entry["height"], entry["tile_width"], entry["tile_height"]) != rows:
            raise ValueError("internal tile round trip failure")
        files[f"canvases/{name}.png"], files[f"tiles/{name}.bin"] = image, raw
        component["entries"].append({"recipe": entry, "rows": rows, "layout": layout,
                                      "canvas_sha256": digest(pack_rows(rows)), "tiles_sha256": digest(raw),
                                      "tile_sha256": [digest(tile) for tile in tiles], "png_sha256": digest(image)})
    template = (Path(__file__).resolve().parents[1] / "assets/canvas-board.html").read_text(encoding="utf-8")
    if template.count("__CANVAS_DATA__") != 1: raise ValueError("invalid board template")
    embedded = json.dumps(component, ensure_ascii=True).replace("<", "\\u003c")
    files["board.html"] = template.replace("__CANVAS_DATA__", embedded).encode("utf-8")
    files["component.json"] = (json.dumps(component, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    frozen = copy.deepcopy(recipe)
    for name, font in fonts.items(): frozen["fonts"][name]["path"] = font["path"]
    files["recipe.json"] = (json.dumps(frozen, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    for relative, content in files.items():
        target = output / relative; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(content)
    result = verify(output / "component.json")
    (output / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__); sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("build"); create.add_argument("--recipe", type=Path, required=True); create.add_argument("--out", type=Path, required=True)
    check = sub.add_parser("verify"); check.add_argument("--component", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = build(args.recipe, args.out) if args.command == "build" else verify(args.component)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
