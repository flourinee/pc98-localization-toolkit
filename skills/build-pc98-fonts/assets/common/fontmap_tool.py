#!/usr/bin/env python3
"""Generic character-map and 1-bpp bitmap-font tool for PC-98 localization."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.collector import CharacterCollector as CharacterCollector
from common.font_commands import (
    command_build_map,
    command_collect,
    command_decode,
    command_encode,
    command_inspect,
    command_render,
    command_verify,
)
from common.glyph_render import render_glyph_mask as render_glyph_mask
from common.pc98_font import (  # noqa: E402
    FontToolError,
)


def build_parser() -> argparse.ArgumentParser:
    from pc98_toolkit.options import ConfiguredParser

    parser = ConfiguredParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    collect = subparsers.add_parser("collect", help="collect characters from translated assets")
    collect.add_argument("--csv", action="append", default=[], help="translation CSV; repeatable")
    collect.add_argument("--csv-root", action="append", default=[], help="recursive CSV directory")
    collect.add_argument("--json", action="append", default=[], help="translation JSON; repeatable")
    collect.add_argument("--text", action="append", default=[], help="plain UTF-8 text; repeatable")
    collect.add_argument("--literal", action="append", default=[], help="literal final text")
    collect.add_argument("--field", action="append", default=[], help="target field; repeatable")
    collect.add_argument(
        "--all-json-strings",
        action=argparse.BooleanOptionalAction,
        help="collect every JSON string except source fields",
    )
    collect.add_argument("--encoding", default="shift_jis", help="native fallback codec")
    collect.add_argument(
        "--selection",
        choices=("cjk", "unencodable", "non-ascii", "all"),
        default="cjk",
        help="which characters require custom slots",
    )
    collect.add_argument("--out", required=True)
    collect.set_defaults(func=command_collect)

    build = subparsers.add_parser("build-map", help="create or stably extend a character map")
    build.add_argument("--chars", required=True, help="required-character JSON from collect")
    build.add_argument("--existing", help="existing map from the same game/project")
    build.add_argument("--profile", help="explicit recovered game layout profile JSON; required without --existing")
    build.add_argument("--donor-policy", choices=("assigned-cjk", "assigned", "all"))
    build.add_argument("--target", action="append", default=[], help="explicit CHAR=SJISHEX assignment")
    build.add_argument(
        "--reserve",
        action="append",
        default=[],
        help="SJISHEX donor code that must retain its native glyph; repeatable",
    )
    build.add_argument("--out", required=True)
    build.set_defaults(func=command_build_map)

    encode = subparsers.add_parser("encode", help="encode Unicode text through a map")
    encode.add_argument("--map", required=True)
    source = encode.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", dest="text_value")
    source.add_argument("--input")
    encode.add_argument("--encoding", help="override the map fallback codec")
    encode.add_argument(
        "--mapping-policy",
        choices=("cjk", "unencodable", "non-ascii", "all"),
        default="cjk",
    )
    encode.add_argument("--out", help="binary output; otherwise print hexadecimal")
    encode.set_defaults(func=command_encode)

    decode = subparsers.add_parser("decode", help="decode mapped/native bytes to Unicode")
    decode.add_argument("--map", required=True)
    source = decode.add_mutually_exclusive_group(required=True)
    source.add_argument("--hex", dest="hex_value")
    source.add_argument("--input")
    decode.add_argument("--encoding", help="override the map fallback codec")
    decode.add_argument("--errors", choices=("strict", "replace"), default="strict")
    decode.add_argument("--out", help="UTF-8 output; otherwise print text")
    decode.set_defaults(func=command_decode)

    render = subparsers.add_parser("render", help="render mapped glyphs into a 1-bpp BMP")
    render.add_argument("--template", required=True, help="uncompressed 1-bpp base BMP")
    render.add_argument("--map", required=True)
    render.add_argument("--font", required=True, help="TTF/OTF/TTC source font")
    render.add_argument("--font-index", type=int, default=0)
    render.add_argument("--font-size", type=int, default=16)
    render.add_argument("--scale", type=int, default=4)
    render.add_argument(
        "--render-mode",
        choices=("fit", "native", "native-mask"),
        default="fit",
        help="native-mask copies a strict 0/255 strike without scaling, trimming, or thresholding",
    )
    render.add_argument("--threshold", type=int, default=160)
    render.add_argument("--x-offset", type=int, default=0)
    render.add_argument("--y-offset", type=int, default=0)
    render.add_argument("--clear-unused", action=argparse.BooleanOptionalAction, help="blank all unused donor cells")
    render.add_argument("--out", required=True)
    render.set_defaults(func=command_render)

    verify = subparsers.add_parser("verify", help="verify map coverage and rendered bitmap")
    verify.add_argument("--map", required=True)
    verify.add_argument("--chars")
    verify.add_argument("--bmp")
    verify.add_argument("--template")
    verify.add_argument("--source-font", help="require every BMP glyph to equal this native strike")
    verify.add_argument("--source-font-size", type=int, default=18)
    verify.add_argument("--source-font-index", type=int, default=0)
    verify.add_argument("--source-x-offset", type=int, default=0)
    verify.add_argument("--source-y-offset", type=int, default=0)
    verify.add_argument("--report")
    verify.set_defaults(func=command_verify)

    inspect = subparsers.add_parser("inspect", help="show code, JIS, cell, and glyph coordinates")
    inspect.add_argument("--map")
    inspect.add_argument("--profile", help="layout profile JSON")
    source = inspect.add_mutually_exclusive_group(required=True)
    source.add_argument("--sjis")
    source.add_argument("--char")
    inspect.set_defaults(func=command_inspect)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "pc98-runtime"))
    from pc98_options import configured_args

    args = configured_args(build_parser(), "build-pc98-fonts", "fontmap_tool.py", argv)
    try:
        handler: Callable[[argparse.Namespace], int] = args.func
        return handler(args)
    except (FontToolError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
