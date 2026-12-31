# SPDX-License-Identifier: GPL-2.0-only
"""Compare independently constructed VRAM and unscaled opaque client frames."""

import json
import runpy
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import patch

from PIL import Image

from helpers import SKILLS, RuntimeCase, dump, skill

routes = skill("debug-pc98-dosbox-x", "compare_routes")


def bind(path):
    return dict(path=path.name, sha256=routes.digest(path.read_bytes()))


class EventComparison(RuntimeCase):
    def test_cli_normalization_insertions_and_rejected_reports(self):
        src, dst, report = (self.root / name for name in ("first", "second", "comparison"))
        script = SKILLS / "debug-pc98-dosbox-x/scripts/compare_event_traces.py"

        def compare(status, *args):
            argv = [str(script), str(src), str(dst), *map(str, args)]
            with (
                patch.object(sys, "argv", argv),
                redirect_stdout(StringIO()) as out,
                redirect_stderr(StringIO()),
                self.assertRaises(SystemExit) as result,
            ):
                runpy.run_path(str(script), run_name="__main__")
            self.assertEqual(result.exception.code, status)
            return out.getvalue()

        original = {"kind": "text", "text": "原文", "parameters": [{"index": 1}], "file_offset": 1}
        candidate = dict(original, text="译文", file_offset=3)
        dump(src, [original])
        dump(dst, {"events": [candidate]})
        self.assertTrue(json.loads(compare(0))["ok"])
        compare(1, "--compare-text", "--compare-addresses", "--report", report)
        difference = json.loads(report.read_text("utf-8"))["differences"][0]
        self.assertEqual(difference["operation"], "replace")
        self.assertEqual(difference["candidate_first"]["file_offset"], 3)
        dump(dst, [candidate, {"kind": "wait"}])
        self.assertIsNone(json.loads(compare(1))["differences"][0]["original_first"])
        dump(dst, [])
        self.assertIsNone(json.loads(compare(1))["differences"][0]["candidate_first"])
        compare(2, "--report", src)
        dump(dst, [0])
        compare(2)


class CapturePairs(RuntimeCase):
    def setUp(self):
        super().setUp()
        self.raw = self.root / "raw"
        self.pixels = self.root / "screen.png"
        self.palette = self.root / "palette"
        self.png_manifest = self.root / "np.json"
        self.vram_manifest = self.root / "dx.json"
        self.image = Image.new("RGB", (640, 400))
        self.image.putpixel((0, 0), (255, 0, 0))
        self.image.save(self.pixels)
        self.raw.write_bytes(b"\x80" + bytes(4 * 32768 - 1))
        self.palette.write_bytes(bytes(3) + b"\xff" + bytes(44))
        event = dict(kind="wait", name="pause", file_offset=2, text="yes")
        self.trace = dump(self.root / "trace", {"ok": True, "events": [event]})
        reference = dict(
            format="pc98-route-capture-v1",
            scope="diagnostic",
            checkpoint="before-menu",
            build="v1",
            initial_state="seed",
            trace=bind(self.trace),
        )
        self.vram = dict(
            reference,
            engine="dosbox-x",
            vram=bind(self.raw),
            palette=bind(self.palette),
            palette_format="rgb8-interleaved",
        )
        self.png = dict(reference, engine="np21w", png=bind(self.pixels))
        dump(self.png_manifest, self.png)
        dump(self.vram_manifest, self.vram)

    def test_visible_diff_and_event_divergence(self):
        a = routes.capture(self.vram_manifest, [])
        b = routes.capture(self.png_manifest, [])
        b["events"][0].update(file_offset=5, text="other")
        self.assertTrue(routes.compare(a, b)["ok"])
        self.assertFalse(routes.compare(a, b, compare_text=True)["ok"])
        self.assertFalse(routes.compare(a, b, compare_addresses=True)["ok"])
        self.image.putpixel((639, 399), (255, 255, 255))
        self.image.save(self.pixels)
        self.png["png"] = bind(self.pixels)
        b = routes.capture(dump(self.png_manifest, self.png), [])
        b["events"].append({"kind": "wait"})
        report = routes.compare(a, b)
        self.assertEqual(report["first_event_difference"], 1)
        self.assertEqual(report["visible_rgb"], {"count": 1, "bbox_inclusive": [639, 399, 639, 399]})
        with self.assertRaisesRegex(ValueError, "each emulator"):
            routes.compare(a, a)
        b["identity"]["scope"] = "natural"
        with self.assertRaisesRegex(ValueError, "scope"):
            routes.compare(a, b)

    def test_invalid_capture_identity_and_cli(self):
        out = self.root / "comparison"

        def run(dst, expected):
            argv = ["compare_routes", str(self.vram_manifest), str(self.png_manifest), "--report", str(dst)]
            with (
                patch.object(sys, "argv", argv),
                redirect_stdout(StringIO()),
                redirect_stderr(StringIO()),
                self.assertRaises(SystemExit) as status,
            ):
                runpy.run_path(routes.__file__, run_name="__main__")
            self.assertEqual(status.exception.code, expected)

        run(out, 0)
        self.assertTrue(json.loads(out.read_text("utf-8"))["ok"])
        run(self.raw, 2)
        self.pixels.write_bytes(b"bad")
        run(out, 2)
        for image in (Image.new("RGB", (320, 200)), Image.new("RGBA", (640, 400))):
            image.save(self.pixels)
            with self.assertRaises(ValueError):
                routes.capture(dump(self.png_manifest, dict(self.png, png=bind(self.pixels))), [])
