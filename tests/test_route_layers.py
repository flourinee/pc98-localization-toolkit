# SPDX-License-Identifier: GPL-2.0-only
import unittest

from helpers import dump
import test_coverage_runtime_routes as route_tests
from test_coverage_runtime_routes import bind, routes


class RouteLayers(unittest.TestCase):
    def test_screenshot_tolerance_and_text_layer(self):
        fixture = route_tests.CapturePairs()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        a = routes.capture(fixture.png_manifest, [])
        fixture.image.putpixel((0, 0), (255, 2, 1))
        fixture.image.save(fixture.pixels)
        spec = dict(fixture.png, png=bind(fixture.pixels), engine="dosbox-x")
        b = routes.capture(dump(fixture.vram_manifest, spec), [])
        self.assertFalse(routes.compare(a, b, rgb_tolerance=1)["ok"])
        b["events"][0]["tick"] = 2
        self.assertFalse(routes.compare(a, b, rgb_tolerance=2)["ok"])
        report = routes.compare(a, b, rgb_tolerance=2, ignore_fields=["tick"])
        self.assertTrue(report["ok"])
        self.assertEqual(report["visible_rgb"]["count"], 1)
        self.assertEqual(report["outside_tolerance"]["count"], 0)
        with self.assertRaisesRegex(ValueError, "two PNGs"):
            routes.compare(a, dict(b, frame="vram"), rgb_tolerance=1)
        text = fixture.root / "text.bin"
        text.write_bytes(bytes(16))
        spec["text_vram"] = dict(bind(text), layout="text-1")
        b = routes.capture(dump(fixture.vram_manifest, spec), [])
        with self.assertRaisesRegex(ValueError, "missing text VRAM"):
            routes.compare(a, b)
        a.update(text_vram=bytes(16), text_layout="text-1")
        self.assertTrue(routes.compare(a, b, rgb_tolerance=2)["ok"])
        a["text_vram"] = bytes(15) + b"x"
        report = routes.compare(a, b, rgb_tolerance=2)
        self.assertEqual(report["text_vram"]["different_bytes"], 1)
        self.assertFalse(report["ok"])
