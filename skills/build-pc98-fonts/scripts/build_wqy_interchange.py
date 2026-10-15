#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a neutral WQY 1bpp glyph interchange, manifest, and PNG atlas."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args


FORMAT = "pc98-wqy-glyph-interchange-v1"
EXPECTED_FONT_HASH = "F6CEE919184896FBCB2DD9CA3F9EC51E697665C56215D13941D5837C4C12C42D"


class InterchangeError(RuntimeError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def pack_rows(rows: list[list[bool]]) -> bytes:
    width = len(rows[0])
    stride = (width + 7) // 8
    output = bytearray()
    for row in rows:
        if len(row) != width:
            raise InterchangeError("inconsistent glyph row width")
        packed = bytearray(stride)
        for x, value in enumerate(row):
            if value:
                packed[x // 8] |= 1 << (7 - x % 8)
        output.extend(packed)
    return bytes(output)


def atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--font", type=Path)
    parser.add_argument("--common-root", type=Path)
    parser.add_argument("--font-size", type=int, default=18)
    parser.add_argument("--render-mode", choices=("native-mask", "native", "fit"), default="native-mask")
    parser.add_argument("--threshold", type=int, default=128)
    parser.add_argument("--x-offset", type=int, default=0)
    parser.add_argument("--y-offset", type=int, default=0)
    parser.add_argument("--columns", type=int, default=32)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = configured_args(parser, "build-pc98-fonts", "build_wqy_interchange.py")
    skill_root = Path(__file__).resolve().parents[1]
    common_root = (args.common_root or skill_root / "assets").resolve()
    sys.path.insert(0, str(common_root))
    try:
        from PIL import Image, ImageFont
        from common.fontmap_tool import render_glyph_mask
        from common.pc98_font import load_font_map
    except ImportError as exc:
        parser.error(f"Pillow/common import failed: {exc}")
    font_path = args.font or (
        skill_root
        / "assets"
        / "common"
        / "FONT_SOURCE_AND_LICENSES"
        / "WenQuanYi Bitmap Song 15px.ttf"
    )
    try:
        font_hash = sha256_file(font_path)
        if font_hash != EXPECTED_FONT_HASH:
            raise InterchangeError(
                f"unexpected WQY font hash {font_hash}; expected {EXPECTED_FONT_HASH}"
            )
        font_map = load_font_map(args.map)
        layout = font_map.layout
        font = ImageFont.truetype(str(font_path), args.font_size)
        entries = []
        component = bytearray()
        masks: list[list[list[bool]]] = []
        for index, entry in enumerate(font_map.entries):
            char = str(entry["char"])
            rows = render_glyph_mask(
                char,
                font,
                layout.glyph_width,
                layout.glyph_height,
                font_size=args.font_size,
                scale=1,
                threshold=args.threshold,
                mode=args.render_mode,
                x_offset=args.x_offset,
                y_offset=args.y_offset,
            )
            raw = pack_rows(rows)
            offset = len(component)
            component.extend(raw)
            masks.append(rows)
            entries.append(
                {
                    "index": index,
                    "char": char,
                    "unicode": f"U+{ord(char):04X}",
                    "code": entry["code"],
                    "offset": offset,
                    "length": len(raw),
                    "sha256": sha256_bytes(raw),
                }
            )
        if not entries:
            raise InterchangeError("font map has no entries")
        binary = bytes(component)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        binary_path = args.out_dir / "pc98-wqy-glyph-interchange.bin"
        manifest_path = args.out_dir / "pc98-wqy-glyph-interchange.json"
        atlas_path = args.out_dir / "pc98-wqy-glyph-atlas.png"
        atomic_bytes(binary_path, binary)
        columns = max(1, args.columns)
        rows_count = (len(masks) + columns - 1) // columns
        atlas = Image.new("1", (columns * layout.glyph_width, rows_count * layout.glyph_height), 1)
        for index, mask in enumerate(masks):
            origin_x = (index % columns) * layout.glyph_width
            origin_y = (index // columns) * layout.glyph_height
            for y, row in enumerate(mask):
                for x, value in enumerate(row):
                    if value:
                        atlas.putpixel((origin_x + x, origin_y + y), 0)
        atlas.save(atlas_path, format="PNG", optimize=False)
        manifest = {
            "format": FORMAT,
            "license": "GPL-2.0-only WITH Font-exception-2.0",
            "source_font": font_path.name,
            "source_font_sha256": font_hash,
            "map_sha256": sha256_file(args.map),
            "interchange_sha256": sha256_bytes(binary),
            "atlas_sha256": sha256_file(atlas_path),
            "glyph_count": len(entries),
            "glyph_width": layout.glyph_width,
            "glyph_height": layout.glyph_height,
            "row_stride": (layout.glyph_width + 7) // 8,
            "bytes_per_glyph": len(binary) // len(entries),
            "font_size": args.font_size,
            "render_mode": args.render_mode,
            "threshold": args.threshold,
            "interchange_note": "Neutral row-major 1bpp masks; not a native game font container.",
            "x_offset": args.x_offset,
            "y_offset": args.y_offset,
            "entries": entries,
        }
        temporary = manifest_path.with_name(manifest_path.name + ".tmp")
        temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, manifest_path)
        print(
            json.dumps(
                {
                    "glyphs": len(entries),
                    "interchange_bytes": len(binary),
                    "interchange_sha256": manifest["interchange_sha256"],
                    "atlas_sha256": manifest["atlas_sha256"],
                },
                ensure_ascii=False,
            )
        )
        return 0
    except (OSError, ValueError, InterchangeError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
