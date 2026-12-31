# SPDX-License-Identifier: GPL-2.0-only
"""FontCanvas v2 source, compositing, tile and editor interchange checks."""

import base64
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from PIL import Image

from helpers import SKILLS, cli, dump
from test_font_canvas import tool

SCRIPT = SKILLS / "compose-native-font-canvas/scripts/font_canvas.py"


class PixelCanvasTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.recipe = self.root / "input.json"
        self.output = self.root / "out"
        self.component = self.output / "component.json"
        self.layer = {
            "rows": ["R.B", "W.B", ".RW"],
            "palette": {".": "#00000000", "R": "#ff0000", "B": "#0000ff80", "W": "#ffffff"},
        }
        self.entry: dict[str, Any] = dict(id="art", width=3, height=3, tile_width=2, tile_height=2, layers=[self.layer])
        self.spec = dict(format=tool.ART_RECIPE, entries=[self.entry])

    def build(self):
        tool.build(dump(self.recipe, self.spec), self.output)
        return tool.read_json(self.component)

    def test_exact_tile_major_rgba_padding_and_opt_in_mono(self):
        data = self.build()
        self.assertEqual(data["pixel_format"], tool.ART_FORMAT)
        self.assertFalse((self.output / "tiles/art.1bpp.bin").exists())
        red, blue, white, clear = "ff0000ff", "0000ff80", "ffffffff", "00000000"
        expected = [
            red,
            clear,
            white,
            clear,
            blue,
            clear,
            blue,
            clear,
            clear,
            red,
            clear,
            clear,
            white,
            clear,
            clear,
            clear,
        ]
        self.assertEqual((self.output / "tiles/art.bin").read_bytes(), bytes.fromhex("".join(expected)))
        self.assertEqual(tool.verify(self.component)["pixels"], 9)
        for settings, expected_hex in [
            ({}, "8000 8080 4000 0000"),
            ({"min_alpha": 129}, "8000 0000 4000 0000"),
            ({"threshold": 76}, "0000 8080 0000 0000"),
            ({"invert": True}, "0080 0000 0000 8000"),
        ]:
            self.entry["mono"] = settings
            self.build()
            self.assertEqual((self.output / "tiles/art.1bpp.bin").read_bytes(), bytes.fromhex(expected_hex))
            self.assertIn("1bpp_conversion", tool.verify(self.component)["checks"])
        with Image.open(self.output / "canvases/art.png") as result:
            self.assertEqual(result.size, (3, 3))
            self.assertEqual(result.getpixel((2, 0)), (0, 0, 255, 128))

    def test_image_pinning_hidden_rgb_mixed_layers_and_rebuild(self):
        source = self.root / "图.png"
        Image.new("RGBA", (2, 2), (10, 20, 30, 0)).save(source)
        self.entry["layers"] = [
            {"image": source.name, "x": 1},
            self.layer,
            {"rows": ["X"], "palette": {"X": "#0000ff80"}},
        ]
        data = self.build()
        frozen = tool.read_json(self.output / "recipe.json")
        image = frozen["entries"][0]["layers"][0]
        self.assertEqual(image["image"], str(source.resolve()))
        self.assertEqual(image["sha256"], tool.digest(source.read_bytes()))
        tool.build(self.output / "recipe.json", self.root / "rebuilt")
        self.assertEqual(
            (self.root / "rebuilt/tiles/art.bin").read_bytes(), (self.output / "tiles/art.bin").read_bytes()
        )
        with Image.open(self.output / "canvases/art.png") as result:
            self.assertEqual(result.getpixel((0, 0)), (127, 0, 128, 255))
            self.assertEqual(result.getpixel((1, 0)), (10, 20, 30, 0))
        source.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "image hash"):
            tool.build(self.output / "recipe.json", self.root / "rebuilt")
        source.unlink()
        self.assertTrue(tool.verify(self.component)["ok"])
        data["images"][image["sha256"]] = "AAAA"
        with self.assertRaisesRegex(ValueError, "source hash"):
            tool.verify(dump(self.component, data))

    def test_board_export_to_cli_and_back_is_lossless(self):
        pixels = bytes((12, 34, 56, 0, 77, 22, 0, 1, 0, 255, 128, 128)) * 3
        encoded = base64.b64encode(pixels).decode("ascii")
        self.entry["layers"] = [dict(width=3, height=3, rgba_base64=encoded)]
        cli(SCRIPT, "build", "--recipe", dump(self.recipe, self.spec), "--out", self.output)
        result = json.loads(cli(SCRIPT, "verify", "--component", self.component).stdout)
        self.assertIn("RGBA_layers", result["checks"])
        board = (self.output / "board.html").read_text("utf-8")
        self.assertIn(encoded, board)
        self.assertNotIn("__CANVAS_DATA__", board)
        with Image.open(self.output / "canvases/art.png") as result:
            self.assertEqual(result.tobytes(), pixels)

    def test_native_text_over_art_reuses_font_metrics(self):
        font = next((SKILLS / "build-pc98-fonts").rglob("WenQuanYi*.ttf"))
        self.spec["fonts"] = {
            "wqy": dict(
                path=str(font),
                sha256=tool.digest(font.read_bytes()),
                size_px=18,
                license="GPL",
                native_size_evidence="fixture",
            )
        }
        self.entry.update(width=31, height=29, tile_width=8, tile_height=8)
        self.entry["layers"].append(dict(font="wqy", text="日", color="#12345699"))
        data = self.build()
        info = data["entries"][0]
        self.assertEqual(len(info["tile_sha256"]), 16)
        with Image.open(self.output / "canvases/art.png") as result:
            self.assertIn((18, 52, 86, 153), result.get_flattened_data())
        self.assertIn("bearing_and_advance", tool.verify(self.component)["checks"])
        info["layout"][1]["placements"][0]["x"] += 1
        with self.assertRaisesRegex(ValueError, "placement"):
            tool.verify(dump(self.component, data))

    def test_reject_bad_sources_and_unsafe_placements(self):
        layer: dict[str, Any]
        for layer in (
            {},
            {"rows": ["0", "01"]},
            {"rows": []},
            {"rows": ["X"]},
            {"rows": ["1"], "palette": {"ab": "#000000"}},
            {"rows": ["1"], "palette": {"1": "bad"}},
            {"rows": ["1"], "x": -1},
            dict(self.layer, y=1),
            dict(self.layer, image="no"),
            dict(width=1, height=1, rgba_base64="!!!"),
            dict(width=1, height=1, rgba_base64="AA=="),
            dict(width=1, height=1, rgba_base64=None),
            {"image": False},
            {"text": "A"},
            {"text": "A", "x": 3},
        ):
            self.entry["layers"] = [layer]
            with self.subTest(layer=layer), self.assertRaises(ValueError):
                self.build()
        self.entry["layers"] = [self.layer]
        for settings in ({"invert": 1}, {"min_alpha": 0}, {"threshold": 256}, {"typo": 0}, True):
            self.entry["mono"] = settings
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                self.build()
        self.assertFalse(self.output.exists())

    def test_version_and_entry_boundaries(self):
        for entries in ([], [dict(self.entry, layers=[])], [dict(self.entry, id="../bad")]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                tool.build(dump(self.recipe, dict(self.spec, entries=entries)), self.output)
        with self.assertRaisesRegex(ValueError, "require a v2"):
            tool.build(dump(self.recipe, dict(self.spec, format=tool.RECIPE)), self.output)
        data = self.build()
        for key in ("format", "pixel_format"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                tool.verify(dump(self.component, {**data, key: "unknown"}))
        data["entries"][0]["recipe"]["layers"] = [{"text": "x", "font": "missing"}]
        with self.assertRaisesRegex(ValueError, "unknown font"):
            tool.verify(dump(self.component, data))

    def test_image_sources_are_deduplicated_and_static_rgba8_only(self):
        source = self.root / "sprite.png"
        self.entry["layers"] = [{"image": source.name}, {"image": source.name, "y": 1}]
        Image.new("P", (3, 1)).save(source)
        data = self.build()
        self.assertEqual(len(data["images"]), 1)
        self.assertTrue(tool.verify(self.component)["ok"])
        with self.assertRaisesRegex(ValueError, "missing image source"):
            tool.verify(dump(self.component, dict(data, images={})))
        Image.new("I;16", (3, 1)).save(source)
        with self.assertRaisesRegex(ValueError, "16-bit"):
            self.build()
        Image.new("RGBA", (3, 1)).save(source, save_all=True, append_images=[Image.new("RGBA", (3, 1), "blue")])
        with self.assertRaisesRegex(ValueError, "static image"):
            self.build()

    def test_image_input_cannot_be_replaced_by_output(self):
        source = self.output / "canvases/art.png"
        source.parent.mkdir(parents=True)
        Image.new("P", (1, 1)).save(source)
        original = source.read_bytes()
        self.entry["layers"] = [{"image": str(source)}]
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.build()
        self.assertEqual(source.read_bytes(), original)

    def test_tile_and_png_tampering_detected(self):
        self.entry["mono"] = {}
        data = self.build()
        for name in ("tiles/art.bin", "tiles/art.1bpp.bin"):
            path = self.output / name
            original = path.read_bytes()
            path.write_bytes(bytes([original[0] ^ 0x80]) + original[1:])
            with self.assertRaisesRegex(ValueError, "tile round trip"):
                tool.verify(self.component)
            path.write_bytes(original + b"\x00")
            with self.assertRaisesRegex(ValueError, "length mismatch"):
                tool.verify(self.component)
            path.write_bytes(original[:-1] + b"\x01")
            with self.assertRaisesRegex(ValueError, "padding"):
                tool.verify(self.component)
            path.write_bytes(original)
        png = self.output / "canvases/art.png"
        Image.new("RGBA", (3, 3), (255, 255, 255, 255)).save(png)
        data["entries"][0]["png_sha256"] = tool.digest(png.read_bytes())
        with self.assertRaisesRegex(ValueError, "PNG readback"):
            tool.verify(dump(self.component, data))
