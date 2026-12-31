# SPDX-License-Identifier: GPL-2.0-only
"""Build a Unicode and Windows Shift-JIS TTF from the same verified PC-98 atlas masks."""

import argparse
import re
import sys
from io import BytesIO
from itertools import groupby
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.errors import require
from pc98_toolkit.font_codec import is_sjis_lead, is_sjis_trail, jis_to_sjis
from pc98_toolkit.io import atomic_write, digest, protect_inputs, read_json
from pc98_toolkit.options import ConfiguredParser, configured_args


def outline(mask, width, height, stride):
    pen = TTGlyphPen(None)
    for y in range(height):
        row = mask[y * stride : (y + 1) * stride]
        x = 0
        for ink, run in groupby((row[i // 8] >> (7 - i % 8)) & 1 for i in range(width)):
            end = x + len(list(run))
            if ink:
                bottom = 64 * (height - 1 - y)
                pen.moveTo((x * 64, bottom))
                pen.lineTo((x * 64, bottom + 64))
                pen.lineTo((end * 64, bottom + 64))
                pen.lineTo((end * 64, bottom))
                pen.closePath()
            x = end
    return pen.glyph()


def legacy_slot(raw, code_format):
    require(
        isinstance(raw, str) and re.fullmatch(r"(?:0[xX])?(?:[0-9a-fA-F]{2}){1,2}", raw) is not None,
        "expected one or two hex bytes",
    )
    code = int(raw, 16)
    if 0x20 <= code <= 0x7E or 0xA1 <= code <= 0xDF:
        return code
    lead, trail = divmod(code, 256)
    if code_format == "jis":
        lead, trail = jis_to_sjis(lead, trail)
    require(is_sjis_lead(lead) and is_sjis_trail(trail), "invalid Shift-JIS slot")
    return lead * 256 + trail


def build(report, payload, family, *, advance_mode="slot", code_format="sjis", monochrome=False):
    require(advance_mode in ("slot", "cell") and code_format in ("sjis", "jis"), "unknown Win16 font policy")
    require(
        report["format"] == "pc98-glyph-interchange-v2"
        and report["interchange_sha256"] == digest(payload)
        and report["ordering"] == "row-major-msb-first-1-is-ink",
        "invalid interchange",
    )
    require(re.fullmatch("[A-Za-z][A-Za-z0-9]{0,30}", family) is not None, "invalid face name")
    width, height, stride = (report[k] for k in ("width", "height", "stride"))
    require(
        0 < width <= 64 and 1 <= height <= 64 and stride == (width + 7) // 8 and bool(report["entries"]),
        "invalid glyph metrics",
    )
    glyphs = {".notdef": TTGlyphPen(None).glyph()}
    codes, chars = {}, {}
    advances = {".notdef": width * 64}
    offset = 0
    for entry in report["entries"]:
        n = stride * height
        bits = payload[offset : offset + n]
        require(
            entry["offset"] == offset and entry["length"] == n == len(bits) and digest(bits) == entry["sha256"],
            "bad glyph extent or fingerprint",
        )
        require(isinstance(entry["char"], str) and len(entry["char"]) == 1, "expected one Unicode character")
        uni, code = ord(entry["char"]), legacy_slot(entry["code"], code_format)
        require(
            0 < uni < 65535 and not 0xD800 <= uni <= 0xDFFF and uni not in chars and code not in codes,
            "duplicate or non-BMP glyph",
        )
        name = f"uni{uni:04X}"
        chars[uni] = codes[code] = name
        glyphs[name] = outline(bits, width, height, stride)
        default = min(width, max(1, height // 2)) if advance_mode == "slot" and code < 256 else width
        advance = entry.get("win16_advance", default)
        require(type(advance) is int and 1 <= advance <= width, "bad Win16 advance")
        advances[name] = advance * 64
        offset += n
    require(offset == len(payload), "extra mask data")
    fb = FontBuilder(height * 64, isTTF=True)
    fb.setupGlyphOrder(list(glyphs))
    fb.setupCharacterMap(chars)
    legacy = CmapSubtable.newSubtable(4)
    legacy.platformID, legacy.platEncID, legacy.language, legacy.cmap = 3, 2, 0, codes
    fb.font["cmap"].tables.append(legacy)
    fb.setupGlyf(glyphs)
    require(all(getattr(g, "xMax", 0) <= advances[k] for k, g in glyphs.items()), "ink exceeds Win16 advance")
    fb.setupHorizontalMetrics({key: (advances[key], getattr(g, "xMin", 0)) for key, g in glyphs.items()})
    fb.setupHorizontalHeader(ascent=height * 64, descent=0)
    fb.setupNameTable(dict(familyName=family, styleName="Regular", fullName=family, psName=family))
    for name_id, text in ((1, family), (2, "Regular"), (4, family), (6, family)):
        fb.font["name"].setName(text, name_id, 3, 1, 0x411)
    fb.setupOS2(
        sTypoAscender=height * 64, sTypoDescender=0, usWinAscent=height * 64, usWinDescent=0, ulCodePageRange1=1 << 17
    )
    fb.setupPost()
    from fontTools.ttLib import newTable
    from fontTools.ttLib.tables.ttProgram import Program

    if monochrome:
        fb.font["gasp"] = newTable("gasp")
        fb.font["gasp"].gaspRange = {65535: 1}
    fb.font["prep"] = newTable("prep")
    program = Program()
    program.fromAssembly(["PUSHB[ ] 1 1", "INSTCTRL[ ]"])
    fb.font["prep"].program = program
    # Signal native hinting to rasterizers which otherwise reinterpret the
    # one-pixel strokes via auto-hinting. The grid itself needs no adjustment.
    fb.font["fpgm"] = newTable("fpgm")
    fb.font["fpgm"].program = Program()
    fb.font["fpgm"].program.fromAssembly(["PUSHB[ ] 0", "POP[ ]"])
    fb.font["head"].created = fb.font["head"].modified = 3400000000
    fb.font.recalcTimestamp = False
    out = BytesIO()
    fb.save(out)
    with TTFont(BytesIO(out.getvalue())) as font:
        require(font.getBestCmap() == chars and font["cmap"].getcmap(3, 2).cmap == codes, "TTF cmap mismatch")
    return out.getvalue()


def main():
    parser = ConfiguredParser(description=__doc__)
    for name in ("manifest", "masks", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--family", required=True)
    parser.add_argument("--advance-mode", choices=("slot", "cell"), default="slot")
    parser.add_argument("--code-format", choices=("sjis", "jis"), default="sjis")
    parser.add_argument("--monochrome", action=argparse.BooleanOptionalAction, default=False)
    args = configured_args(parser, "build-pc98-fonts", "build_win16_ttf.py")
    protect_inputs(args.out, [args.manifest, args.masks])
    data = build(
        read_json(args.manifest),
        args.masks.read_bytes(),
        args.family,
        advance_mode=args.advance_mode,
        code_format=args.code_format,
        monochrome=args.monochrome,
    )
    atomic_write(args.out, data, overwrite=False)


if __name__ == "__main__":
    main()
