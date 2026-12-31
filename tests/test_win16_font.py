# SPDX-License-Identifier: GPL-2.0-only
import tempfile
import unittest
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from helpers import SKILLS, cli_run, fixture_font, skill

from pc98_toolkit.errors import AdapterError


class Win16Font(unittest.TestCase):
    def test_interchange(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            profile, source, _ = fixture_font(directory)
            dst = directory / "glyphs"
            report = skill("build-pc98-fonts", "build_font_interchange").build(profile, source, dst)
            script = SKILLS / "build-pc98-fonts/scripts/build_win16_ttf.py"
            output = directory / "TEST.TTF"
            params = [
                "--family",
                "TestFace",
                "--manifest",
                dst / "glyphs.json",
                "--masks",
                dst / "glyphs.bin",
                "--out",
                output,
            ]
            cli_run(script, *params)
            masks = (dst / "glyphs.bin").read_bytes()
            tool = skill("build-pc98-fonts", "build_win16_ttf")
            self.assertEqual(output.read_bytes(), tool.build(report, masks, "TestFace"))
            font = ImageFont.truetype(str(output), 16)
            with TTFont(output) as tt:
                for entry in report["entries"]:
                    self.assertEqual(
                        tt.getBestCmap()[ord(entry["char"])], tt["cmap"].getcmap(3, 2).cmap[int(entry["code"], 16)]
                    )
                    mask = font.getmask(entry["char"], mode="1")
                    self.assertTrue(any(mask))
                    image = Image.new("1", (16, 16))
                    ImageDraw.Draw(image).text((0, 0), entry["char"], font=font, fill=1)
                    self.assertEqual(image.tobytes(), masks[entry["offset"] : entry["offset"] + 32])
            invalid: dict[str, Any]
            for invalid in ({"entries": []}, {"stride": 1}, {"entries": [report["entries"][0]]}):
                with self.assertRaises(AdapterError):
                    tool.build(report | invalid, masks, "Test")
