# SPDX-License-Identifier: GPL-2.0-only
"""Exercise shipped flat font commands against a four-cell synthetic atlas."""

import io
import json
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

from PIL import Image, ImageFont

from helpers import SKILLS, cli, collector, dump, fixture, fixture_font, tm

from common import bmp1, fontmap_tool, glyph_render
from common import font_map as fm
from common.collector import load_required_chars
from common.sjis import FontToolError, sjis_to_jis

DIR = SKILLS / "build-pc98-fonts"
WQY = next(DIR.rglob("WenQuanYi*.ttf"))


class FontCommands(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        _, self.map, self.mapping = fixture_font(self.root)
        self.layout = self.mapping.layout
        self.data = self.mapping.to_data()
        self.file = self.root / "file"
        self.out = self.root / "out"
        self.base = self.root / "blank.bmp"
        Image.new("1", (16, 64), 1).save(self.base)

    def command(self, *args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        old = list(sys.path)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = fontmap_tool.main(list(map(str, args)))
        finally:
            sys.path[:] = old
        self.assertEqual(code, expected, (args, out.getvalue(), err.getvalue()))
        if expected and not out.getvalue():
            self.assertIn("error:", err.getvalue())
        return out.getvalue().strip()

    def test_collect_provenance_ignores_source_and_duplicate_files(self):
        csv = self.root / "translations.csv"
        csv.write_text("id,translation,target\n,日日,\n2,,山\n", encoding="utf-8-sig")
        self.file.write_text("火", encoding="utf8")
        doc = dump(self.root / "translations.json", {"source": "错", "tree": ["金", {"target": "水"}, 4]})
        self.command(
            "collect",
            "--csv",
            csv,
            "--csv-root",
            self.root,
            "--json",
            doc,
            "--text",
            self.file,
            "--literal",
            "月日",
            "--out",
            self.out,
        )
        result = json.loads(self.out.read_text("utf8"))
        self.assertEqual(result["characters"], list("日山水火月"))
        self.assertEqual(len(result["sources"]["日"]), 2)
        self.assertEqual(len(result["inputs"]), 4)
        self.command("collect", "--field", "target", "--json", doc, "--all-json-strings", "--out", self.out)
        self.assertEqual(load_required_chars(self.out), (list("金水"), {}))
        for args in [
            (),
            ("--csv-root", self.file),
            ("--csv", self.file),
            ("--csv", "missing.csv"),
            ("--text", self.root),
            ("--json", self.root),
            ("--json", self.file),
        ]:
            self.command("collect", *args, "--out", self.out, expected=1)

    def test_bad_required_chars_and_explicit_targets(self):
        for path in (self.file, self.base.parent):
            with self.assertRaises(FontToolError):
                load_required_chars(path)
        self.file.write_text("bad json")
        for loader in [load_required_chars, fm.load_font_map, fm.load_layout]:
            for path in [self.file, self.root / "gone.json"]:
                with self.subTest(loader=loader, path=path), self.assertRaises(FontToolError):
                    loader(path)
        for value in [
            {},
            {"characters": [None]},
            {"characters": [], "targets": 0},
            {"characters": ["日"], "targets": {"a": 3}},
        ]:
            with self.assertRaises(FontToolError):
                load_required_chars(dump(self.file, value))
        self.assertEqual(
            load_required_chars(dump(self.file, dict(characters=["日", "日"], targets=None))), (["日"], {})
        )
        codes = [s.code.hex() for s in fm.iter_font_slots(self.layout)]
        dump(self.file, dict(characters=["日", "中"], targets={"中": codes[0]}))
        base = ("build-map", "--chars", self.file, "--out", self.out, "--existing", self.map)
        for arg in ["bad", "xx=00", "中=ffff", "月=1"]:
            self.command(*base, "--target", arg, expected=1)
        self.command(*base, "--target", "日=2", "--target", "日=3", expected=1)
        self.command(*base, "--target", "日=" + codes[1])
        self.assertEqual(fm.load_font_map(self.out), self.mapping)
        self.command("build-map", "--chars", self.file, "--out", self.out, "--profile", self.map)
        self.assertEqual(fm.load_font_map(self.out).char_to_bytes, self.mapping.char_to_bytes)

    def test_map_layout_aliases_and_bounds(self):
        profile = dict(self.data["layout"])
        compact = {
            k: v for k, v in profile.items() if not k.startswith(("jis", "cell_", "glyph_width", "glyph_height"))
        }
        compact.update(cell=16, glyph=16, jis_byte1_range=[48, 48], jis_byte2_range=["0x21", "0x24"])
        self.assertEqual(fm.load_layout({"layout": compact}), self.layout)
        self.assertIs(fm.load_layout(self.layout), self.layout)
        # In JIS X 0213 one cell can represent two Unicode scalar values.
        row, col = sjis_to_jis(0x82, 0xF5)
        combining = replace(
            self.layout, jis1_start=row, jis1_end=row, jis2_start=col, jis2_end=col, fallback_encoding="shift_jis_2004"
        )
        self.assertIsNone(fm.slot_for_jis(combining, row, col).original)
        self.assertEqual(self.layout.physical_capacity, 4)
        invalid_layouts: list[Any] = [None, {}, {"layout": []}]
        for bad in invalid_layouts:
            with self.assertRaises(FontToolError):
                fm.load_layout(bad)
        for field, value in [
            ("name", 3),
            ("cell_height", True),
            ("glyph_width", 0),
            ("jis1_start", 0),
            ("jis2_end", 128),
            ("origin_y", -1),
            ("glyph_offset_x", -1),
            ("glyph_width", 17),
            ("glyph_height", 17),
            ("image_width", 8),
            ("jis1_range", [0]),
            ("jis1_range", ["X", 5]),
            ("jis2_range", [True, 1]),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(FontToolError):
                fm.FontLayout.from_data(profile | {field: value})
        with self.assertRaises(FontToolError):
            self.layout.cell_coords(0x31, 0x21)
        unassigned = replace(self.layout, jis1_start=0x7E, jis1_end=0x7E)
        self.assertEqual(list(fm.iter_font_slots(unassigned, "assigned")), [])
        self.assertEqual(list(fm.iter_font_slots(unassigned)), [])
        self.assertEqual(len(list(fm.iter_font_slots(unassigned, "all"))), 4)
        with self.assertRaises(FontToolError):
            list(fm.iter_font_slots(self.layout, "unknown"))

    def test_map_load_checks_aliases_owners_and_reservations(self):
        entry = dict(self.data["entries"][0])
        legacy = {"char": entry["char"], "encoded": entry["code"], "jis_bytes": entry["jis"]}
        legacy_map = fm.font_map_from_data(dict(self.data, entries=[legacy], allocation=None))
        self.assertEqual(legacy_map.char_to_bytes["中"], self.mapping.char_to_bytes["中"])
        code = list(fm.iter_font_slots(self.layout))[-1].code
        reserved = fm.font_map_from_data(dict(self.data, allocation={"reserved_codes": [code.hex()] * 2}))
        self.assertEqual(reserved.reserved_codes, (code,))
        invalid = [[], {}, dict(self.data, entries="invalid")]
        for bad in [1, [False], ["zz"], ["40"], ["8140"], [entry["code"]]]:
            invalid.append(dict(self.data, allocation={"reserved_codes": bad}))
        for bad_entry in [
            None,
            {},
            {"char": "日"},
            {"char": "日", "code": "GG"},
            dict(entry, code="88"),
            dict(entry, code="8140"),
            dict(entry, jis="1122"),
            dict(entry, original="X"),
            entry,
            dict(entry, char="月"),
        ]:
            invalid.append(dict(self.data, entries=[entry, bad_entry]))
        for item in invalid:
            with self.subTest(item=item), self.assertRaises(FontToolError):
                fm.font_map_from_data(item)

    def test_map_extensions_never_reassign_existing_characters(self):
        cells = [s.code for s in fm.iter_font_slots(self.layout)]
        for bad in [
            dict(layout=replace(self.layout, name="new")),
            dict(donor_policy="all"),
            dict(reserved_codes=["z"]),
            dict(reserved_codes=["8140"]),
            dict(reserved_codes=[cells[1]]),
            dict(reserved_codes=[cells[2]], explicit_targets={"月": cells[2]}),
        ]:
            with self.subTest(bad=bad), self.assertRaises(FontToolError):
                fm.build_font_map("月", **({"existing": self.mapping, "layout": self.layout} | bad))
        invalid_targets: list[dict[str, str | bytes]] = [
            {"xx": cells[3]},
            {"月": "xx"},
            {"月": "8140"},
            {"中": cells[3]},
            {"月": cells[0]},
        ]
        for targets in invalid_targets:
            with self.subTest(targets=targets), self.assertRaises(FontToolError):
                fm.build_font_map("月", self.layout, existing=self.mapping, explicit_targets=targets)
        with self.assertRaisesRegex(FontToolError, "exceeds"):
            fm.build_font_map("中日月火水", self.layout)
        result, added = fm.build_font_map(
            "中月月",
            self.layout,
            existing=self.mapping,
            reserved_codes=[cells[2]] * 2,
            explicit_targets={"月": cells[3]},
        )
        self.assertEqual(added, ["月"])
        self.assertEqual(result.reserved_codes, (cells[2],))
        self.assertEqual(result.char_to_bytes["月"], cells[3])

    def test_encode_decode_inspect(self):
        text = "A中日"
        self.file.write_text(text, encoding="utf-8-sig")
        code = self.command("encode", "--map", self.map, "--text", text)
        self.command("encode", "--map", self.map, "--input", self.file, "--out", self.out)
        self.assertEqual(self.out.read_bytes(), bytes.fromhex(code))
        self.assertEqual(self.command("decode", "--map", self.map, "--hex", code), text)
        self.command("decode", "--map", self.map, "--input", self.out, "--out", self.file)
        self.assertEqual(self.file.read_text("utf8"), text)
        for cmd in ["encode", "decode"]:
            self.command(cmd, "--map", self.map, "--input", self.root, expected=1)
        self.command("decode", "--map", self.map, "--hex", "xx", expected=1)
        info = json.loads(self.command("inspect", "--map", self.map, "--char", "中"))
        self.assertEqual(info["owner"], "中")
        self.assertEqual(json.loads(self.command("inspect", "--map", self.map, "--sjis", info["sjis"])), info)
        self.assertIsNone(json.loads(self.command("inspect", "--profile", self.map, "--sjis", info["sjis"]))["owner"])
        for args in [("--char", "中"), ("--map", self.map, "--char", "X"), ("--sjis", "Z"), ("--sjis", "44")]:
            self.command("inspect", "--profile", self.map, *args, expected=1)
        cli(DIR / "assets/common/fontmap_tool.py", "inspect", "--map", self.map, "--char", "日")

    def test_bmp_render_verify_and_source_comparison(self):
        render = (
            "render",
            "--map",
            self.map,
            "--template",
            self.base,
            "--scale",
            "1",
            "--font-size",
            "18",
            "--font",
            WQY,
            "--render-mode",
            "native-mask",
            "--out",
            self.out,
        )
        verify = ("verify", "--map", self.map, "--bmp", self.out, "--source-font", WQY)
        self.command(*render, "--clear-unused")
        result = json.loads(self.command(*verify, "--template", self.base, "--report", self.file))
        self.assertTrue(result["source_masks"]["ok"])
        self.assertGreater(result["bitmap"]["changed_pixels"], 0)
        self.command(*verify, "--source-font", self.root, expected=1)
        self.command("verify", "--map", self.map, "--bmp", self.out)
        self.command(*verify, "--bmp", self.base, expected=1)
        self.command("verify", "--map", self.map)
        for opt in ["--source-font", "--template"]:
            self.command("verify", "--map", self.map, opt, WQY, expected=1)
        for required, expected in [("中日", 0), ("中月", 1)]:
            self.command(
                "verify",
                "--map",
                self.map,
                "--chars",
                dump(self.file, {"characters": list(required)}),
                expected=expected,
            )
        for args in [("--threshold", "-1"), ("--font-size", "0"), ("--out", self.base), ("--font", self.root)]:
            self.command(*render, *args, expected=1)
        with patch.dict(sys.modules, {"PIL": None}):
            self.command(*render, expected=1)
            self.command(*verify, expected=1)

    def test_bitmap_header_bounds_and_ink(self):
        with self.assertRaises(FontToolError):
            bmp1.Bmp1Image.load(self.file)
        raw = self.base.read_bytes()
        for payload in [
            b"",
            raw[:14] + bytes(4) + raw[18:],
            raw[:28] + b"\x08" + raw[29:],
            raw[:18] + bytes(4) + raw[22:],
            raw[:-1],
        ]:
            self.file.write_bytes(payload)
            with self.assertRaises(FontToolError):
                bmp1.Bmp1Image.load(self.file)
        image = bmp1.Bmp1Image.load(self.base)
        for bit in range(2):
            image.set_bit(9, 5, bit)
            self.assertEqual(image.get_bit(9, 5), bit)
        image.blit_mask(6, 1, [[True, False, True]])
        self.assertEqual(image.black_pixels(1, 0, 10, 4), 2)
        with self.assertRaises(ValueError):
            image.set_bit(0, 0, 2)
        for invalid in (
            lambda: image.require_layout(replace(self.layout, image_width=20)),
            lambda: image.get_bit(16, 0),
            lambda: image.get_bit(0, -1),
            lambda: image.set_bit(-1, 0, 0),
            lambda: image.clear(-1, 0, 3, 4),
            lambda: image.blit_mask(0, 0, [[True], []]),
        ):
            with self.assertRaises(FontToolError):
                invalid()
        top = bytearray(raw)
        struct.pack_into("<i", top, 22, -64)
        self.file.write_bytes(top)
        self.assertEqual(bmp1.Bmp1Image.load(self.file).height, -64)
        with (
            patch.object(bmp1, "resolve", side_effect=ValueError("unexpected backend")),
            self.assertRaisesRegex(FontToolError, "unexpected backend"),
        ):
            bmp1.verify_bmp(self.mapping, image)
        with (
            patch.object(bmp1, "_bitmap_backend", return_value=Mock(side_effect=ValueError("backend rejection"))),
            self.assertRaisesRegex(FontToolError, "backend rejection"),
        ):
            bmp1.verify_bmp(self.mapping, image)
        with patch.object(bmp1, "_bitmap_backend", return_value=None), self.assertRaises(FontToolError):
            self.mapping.entries[0]["glyph_x"] = 1
            bmp1.verify_bmp(self.mapping, image)
        with patch.object(bmp1, "_bitmap_backend", return_value=lambda *args: ([0], 3, 2)):
            result = bmp1.verify_bmp(self.mapping, image, image)
            self.assertEqual(result["empty_glyphs"], ["中"])
            self.assertFalse(result["ok"])

    def test_strike_scaling_and_clipping_failures(self):
        font = ImageFont.truetype(str(WQY), 18)

        def draw(ch="中", w=16, h=16, mode="native", scale=1, x=0, threshold=128):
            return glyph_render.render_glyph_mask(
                ch, font, w, h, font_size=18, threshold=threshold, mode=mode, scale=scale, x_offset=x, y_offset=0
            )

        for method in ["fit", "native", "native-mask"]:
            self.assertTrue(any(map(any, draw(mode=method))))
        failures: list[dict[str, Any]] = [
            dict(ch=" "),
            dict(scale=2),
            dict(w=2),
            dict(x=40),
            dict(threshold=0),
            dict(mode="bad"),
            dict(mode="native-mask", ch=" "),
            dict(mode="native-mask", scale=3),
            dict(mode="native-mask", w=3),
            dict(mode="native-mask", x=32),
        ]
        for kw in failures:
            with self.subTest(kw=kw), self.assertRaises(FontToolError):
                draw(**kw)
        with patch.dict(sys.modules, {"PIL": None}), self.assertRaises(FontToolError):
            draw()
        with patch("PIL.ImageDraw.ImageDraw.textbbox", return_value=None), self.assertRaises(FontToolError):
            draw()

    def test_effective_chars_extras_and_integrity(self):
        master = fixture(self.root, ["日", "天", "水"])
        rows = [r for _, r in tm.text_records(master)]
        rows[0]["translation_final"] = "月"
        rows[0]["translation_draft"] = "月"
        rows[2]["scope_reason"] = "game identifier"
        rows[2]["scope"] = "resource_key"
        manifest = dump(self.file, master)
        item = {"id": "title", "text": "山", "text_sha256": tm.digest("山".encode()), "kind": "credits"}
        extra = self.root / "extra.json"
        pack = {"format": "pc98-font-extra-text-v1", "texts": [item]}
        result = collector.collect(manifest, extras=[dump(extra, pack)])
        self.assertEqual(result["extra_ids"], ["title"])
        self.assertEqual(result["characters"], ["月", "山"])
        for malformed in [{}, dict(pack, texts=[item, item]), dict(pack, texts=[dict(item, text="天")])]:
            with self.assertRaises(ValueError):
                collector.collect(manifest, extras=[dump(extra, malformed)])
        cli(DIR / "scripts/collect_effective_chars.py", "--manifest", manifest, "--out", self.out)
        cli(DIR / "scripts/collect_effective_chars.py", "--manifest", manifest, "--out", manifest, expected=2)

    def test_standalone_demo_adapter_and_flat_profile_exports(self):
        from helpers import skill

        facade = skill("build-pc98-fonts", "font_sources")
        profile = facade.load_profile(self.root / "sources.json", distribution=True)
        self.assertEqual(facade.sha(WQY), profile["sources"][0]["sha256"])
        module = skill("build-pc98-fonts", "font_container_adapter")
        adapter = module.DemoRowMajor1BppAdapter()
        spec = module.NativeFontSpec(3, 1, 1, "msb", "top-down", "explicit-map")
        mask = [[True, False, True]]
        self.assertEqual(adapter.encode_glyph(mask, spec), b"\xa0")
        self.assertEqual(adapter.decode_glyph(b"\xa0", spec), mask)
        for args in [(mask, replace(spec, bpp=2)), ([[]], spec)]:
            with self.assertRaises(module.FontAdapterError):
                adapter.encode_glyph(*args)
        with self.assertRaises(module.FontAdapterError):
            adapter.decode_glyph(b"", spec)
        with self.assertRaises(module.FontAdapterError):
            adapter.inject(b"", {})
        with (
            patch.object(adapter, "decode_glyph", return_value=[[False] * 3]),
            self.assertRaisesRegex(module.FontAdapterError, "changed pixels"),
        ):
            adapter.verify_glyph_roundtrip(mask, spec)
        self.assertIn("self_test=ok", cli(module.__file__, "self-test").stdout)
        cli(module.__file__, "unknown", expected=2)
