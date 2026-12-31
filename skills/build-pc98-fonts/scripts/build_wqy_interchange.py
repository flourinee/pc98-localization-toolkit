#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a neutral WQY 1bpp glyph interchange, manifest, and PNG atlas."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_base if (_base / "pc98_toolkit").is_dir() else _base.parent / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.io import CLI_ERRORS, digest, protect_inputs, sha256_file

FORMAT = "pc98-wqy-glyph-interchange-v1"
EXPECTED_FONT_HASH = "F6CEE919184896FBCB2DD9CA3F9EC51E697665C56215D13941D5837C4C12C42D"


def main() -> int:
    parser = ConfiguredParser(description=__doc__)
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
    if args.common_root:
        sys.path.insert(0, str(args.common_root.resolve()))
    from build_font_interchange import publish, render

    font_path = args.font or (
        skill_root / "assets" / "common" / "FONT_SOURCE_AND_LICENSES" / "WenQuanYi Bitmap Song 15px.ttf"
    )
    try:
        protect_inputs(args.out_dir, [args.map, font_path])
        font_hash = sha256_file(font_path)
        if font_hash != EXPECTED_FONT_HASH.lower():
            raise ValueError(f"unexpected WQY font hash {font_hash}")
        source = dict(
            id="wqy",
            path=str(font_path.resolve()),
            sha256=font_hash,
            font_size=args.font_size,
            threshold=args.threshold,
            render_mode=args.render_mode,
            x_offset=args.x_offset,
            y_offset=args.y_offset,
            license="GPL-2.0-only WITH Font-exception-2.0",
        )
        result, binary, atlas = render(
            {"sources": [source], "default_source": "wqy"},
            skill_root,
            args.map,
            max(1, args.columns),
            fixed_columns=True,
        )
        entries = [
            dict(
                index=i,
                unicode=f"U+{ord(item['char']):04X}",
                **{k: item[k] for k in ("char", "code", "offset", "length", "sha256")},
            )
            for i, item in enumerate(result["entries"])
        ]
        manifest = {
            "format": FORMAT,
            "license": "GPL-2.0-only WITH Font-exception-2.0",
            "source_font": font_path.name,
            "source_font_sha256": font_hash,
            "map_sha256": result["map_sha256"],
            "interchange_sha256": digest(binary),
            "atlas_sha256": digest(atlas),
            "glyph_count": len(entries),
            "glyph_width": result["width"],
            "glyph_height": result["height"],
            "row_stride": result["stride"],
            "bytes_per_glyph": len(binary) // len(entries),
            "font_size": args.font_size,
            "render_mode": args.render_mode,
            "threshold": args.threshold,
            "x_offset": args.x_offset,
            "y_offset": args.y_offset,
            "entries": entries,
        }
        publish(args.out_dir, manifest, binary, atlas, "pc98-wqy-glyph-interchange", "pc98-wqy-glyph-atlas.png")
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
    except CLI_ERRORS as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
