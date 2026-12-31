import tempfile
import unittest
from pathlib import Path

from helpers import dump, skill

tool = skill("compose-native-font-canvas", "font_canvas")


def glyph(rows=("010", "111", "101"), bearing=(0, 0), advance=4):
    value = {
        "width": len(rows[0]) if rows else 0,
        "height": len(rows),
        "rows": list(rows),
        "bearing": list(bearing),
        "advance": advance,
    }
    value["mask_sha256"] = tool.glyph_hash(value)
    return value


def entry(**updates):
    value = {
        "id": "demo",
        "text": "A",
        "font": "synthetic",
        "width": 8,
        "height": 8,
        "tile_width": 4,
        "tile_height": 4,
        "align": "left",
        "valign": "top",
        "line_height": 4,
    }
    value.update(updates)
    return value


class FontCanvasTests(unittest.TestCase):
    def test_bearing_and_cell_centering_are_independent(self):
        rows, layout = tool.compose(entry(align="center", valign="center"), {"A": glyph(bearing=(1, 1))}, 3)
        self.assertEqual(layout["lines"], [{"line": 0, "x": 2, "y": 2, "advance_width": 4}])
        self.assertEqual(rows[3], "00001000")
        self.assertEqual(rows[4], "00011100")
        self.assertEqual(layout["placements"][0]["bearing"], [1, 1])

    def test_glyph_can_cross_a_tile_boundary(self):
        rows, _ = tool.compose(entry(offset_x=3), {"A": glyph()}, 3)
        tiles = tool.split_tiles(rows, 4, 4)
        self.assertEqual(tiles[0], bytes.fromhex("00 10 10 00"))
        self.assertEqual(tiles[1], bytes.fromhex("80 C0 40 00"))
        self.assertEqual(tool.join_tiles(b"".join(tiles), 8, 8, 4, 4), rows)

    def test_tight_advance_preserves_all_source_strokes(self):
        source = glyph(("10", "11"), advance=3)
        rows, layout = tool.compose(entry(text="AA", advance=2), {"A": source}, 2)
        self.assertEqual(rows[:2], ["10100000", "11110000"])
        self.assertEqual([p["ink_pixels"] for p in layout["placements"]], [3, 3])

    def test_overlap_is_explicit_and_counted(self):
        source = glyph(("11",), advance=2)
        with self.assertRaisesRegex(ValueError, "overlaps"):
            tool.compose(entry(text="AA", advance=1), {"A": source}, 1)
        rows, layout = tool.compose(entry(text="AA", advance=1, allow_ink_overlap=True), {"A": source}, 1)
        self.assertEqual(rows[0], "11100000")
        self.assertEqual(layout["overlap_pixels"], 1)

    def test_ink_overflow_fails_without_cropping(self):
        with self.assertRaisesRegex(ValueError, "ink outside"):
            tool.compose(entry(offset_x=-1), {"A": glyph()}, 3)
        with self.assertRaisesRegex(ValueError, "line advance"):
            tool.compose(entry(text="AAA"), {"A": glyph()}, 3)

    def test_multiline_order_and_blank_line_preservation(self):
        rows, layout = tool.compose(entry(text="A\nA", height=12, line_height=4, valign="center"), {"A": glyph()}, 3)
        self.assertEqual([line["y"] for line in layout["lines"]], [2, 6])
        self.assertEqual(rows[2], rows[6])
        rows, layout = tool.compose(entry(text="A\n\nA", height=12, line_height=4), {"A": glyph()}, 3)
        self.assertEqual(rows[4:8], ["00000000"] * 4)

    def test_odd_width_tile_padding_and_known_bit_order(self):
        rows = ["1000010001", "0000100001"]
        tiles = tool.split_tiles(rows, 5, 1)
        self.assertEqual(tiles, [b"\x80", b"\x88", b"\x08", b"\x08"])
        self.assertEqual(tool.join_tiles(b"".join(tiles), 10, 2, 5, 1), rows)
        with self.assertRaisesRegex(ValueError, "padding"):
            tool.unpack_rows(b"\x81", 5, 1)

    def test_png_reads_back_pixels_and_rejects_corruption(self):
        rows = ["10001", "00100", "11111"]
        encoded = tool.png_bytes(rows)
        self.assertEqual(tool.read_png(encoded, 5, 3), rows)
        damaged = bytearray(encoded)
        damaged[45] ^= 1
        with self.assertRaises(ValueError):
            tool.read_png(bytes(damaged), 5, 3)
        with self.assertRaises(ValueError):
            tool.read_png(encoded[:20], 5, 3)
        with self.assertRaises(ValueError):
            tool.read_png(encoded, 4, 3)

    def test_verify_checks_even_unreferenced_source_masks(self):
        source = glyph()
        source["rows"][0] = "111"
        with tempfile.TemporaryDirectory() as tmp:
            component = dump(
                Path(tmp) / "component.json",
                {
                    "format": tool.COMPONENT,
                    "fonts": {"synthetic": {"size_px": 3, "glyphs": {"A": glyph(), "B": source}}},
                    "entries": [{"recipe": entry()}],
                },
            )
            with self.assertRaisesRegex(ValueError, "hash"):
                tool.verify(component)

    def test_mask_changes_cannot_reuse_source_hash(self):
        source = glyph()
        source["rows"][0] = "111"
        with self.assertRaisesRegex(ValueError, "hash"):
            tool.validate_glyph(source)

    def test_controls_missing_glyph_and_invalid_geometry_fail(self):
        for update in ({"text": "A\x1f"}, {"text": "B"}, {"tile_width": 3}, {"id": "../bad"}, {"width": True}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                tool.compose(entry(**update), {"A": glyph()}, 3)


if __name__ == "__main__":
    unittest.main()
