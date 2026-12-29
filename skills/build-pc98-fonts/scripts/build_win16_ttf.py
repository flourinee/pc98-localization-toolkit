# SPDX-License-Identifier: GPL-2.0-only
"""Build a Unicode and Windows Shift-JIS TTF from the same verified PC-98 atlas masks."""

import argparse
from io import BytesIO
from itertools import groupby
from pathlib import Path
import re
import sys

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.io import atomic_write, digest, protect_inputs, read_json
from pc98_toolkit.static_op_spec import require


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


def build(report, payload, family):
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
    offset = 0
    for entry in report["entries"]:
        n = stride * height
        bits = payload[offset : offset + n]
        require(
            entry["offset"] == offset and entry["length"] == n == len(bits) and digest(bits) == entry["sha256"],
            "bad glyph extent or fingerprint",
        )
        uni, code = ord(entry["char"]), int(entry["code"], 16)
        require(
            0 < uni < 65535 and 0 < code < 65535 and uni not in chars and code not in codes,
            "duplicate or non-BMP glyph",
        )
        name = f"uni{uni:04X}"
        chars[uni] = codes[code] = name
        glyphs[name] = outline(bits, width, height, stride)
        offset += n
    require(offset == len(payload), "extra mask data")
    fb = FontBuilder(height * 64, isTTF=True)
    fb.setupGlyphOrder(list(glyphs))
    fb.setupCharacterMap(chars)
    legacy = CmapSubtable.newSubtable(4)
    legacy.platformID, legacy.platEncID, legacy.language, legacy.cmap = 3, 2, 0, codes
    fb.font["cmap"].tables.append(legacy)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics({key: (width * 64, getattr(g, "xMin", 0)) for key, g in glyphs.items()})
    fb.setupHorizontalHeader(ascent=height * 64, descent=0)
    fb.setupNameTable(dict(familyName=family, styleName="Regular", fullName=family, psName=family))
    fb.setupOS2(
        sTypoAscender=height * 64, sTypoDescender=0, usWinAscent=height * 64, usWinDescent=0, ulCodePageRange1=1 << 17
    )
    fb.setupPost()
    from fontTools.ttLib import newTable
    from fontTools.ttLib.tables.ttProgram import Program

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
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "masks", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--family", required=True)
    args = parser.parse_args()
    protect_inputs(args.out, [args.manifest, args.masks])
    atomic_write(args.out, build(read_json(args.manifest), args.masks.read_bytes(), args.family), overwrite=False)


if __name__ == "__main__":
    main()
