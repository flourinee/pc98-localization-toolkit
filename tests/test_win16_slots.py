# SPDX-License-Identifier: GPL-2.0-only
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont

from helpers import cli_run, dump, skill

from pc98_toolkit.errors import AdapterError

tool = skill("build-pc98-fonts", "build_win16_ttf")


class Win16Slots(unittest.TestCase):
    def test_sjis_validation(self):
        for code in ("3021", "20ff", "81", "817f", "123", "ff", "00"):
            with self.assertRaises(AdapterError):
                tool.legacy_slot(code, "sjis")
        self.assertEqual(tool.legacy_slot("3021", "jis"), 0x889F)
        self.assertEqual(tool.legacy_slot("F040", "sjis"), 0xF040)
        self.assertEqual(tool.legacy_slot("A1", "sjis"), 0xA1)

    def test_metrics_and_names(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        bits = bytes.fromhex("8000") * 16
        payload = bits * 2
        entries = [
            dict(char=char, code=code, offset=i * 32, length=32, sha256=tool.digest(bits))
            for i, (char, code) in enumerate([("A", "41"), ("字", "889F")])
        ]
        report = dict(
            format="pc98-glyph-interchange-v2",
            interchange_sha256=tool.digest(payload),
            ordering="row-major-msb-first-1-is-ink",
            width=16,
            height=16,
            stride=2,
            entries=entries,
        )
        config = dump(
            root / "config.json",
            dict(
                format="pc98-skill-options-v1",
                skill="build-pc98-fonts",
                options=dict(win16_family="Test", win16_monochrome=True),
                context={},
            ),
        )
        masks = root / "masks.bin"
        masks.write_bytes(payload)
        path = root / "font.ttf"
        cli_run(
            tool.__file__,
            "--config",
            config,
            "--manifest",
            dump(root / "glyphs.json", report),
            "--masks",
            masks,
            "--out",
            path,
        )
        with TTFont(path) as tt:
            self.assertEqual(tt["name"].getName(1, 3, 1, 0x411).toUnicode(), "Test")
            self.assertEqual(tt["gasp"].gaspRange, {65535: 1})
            self.assertEqual([tt["hmtx"][tt.getBestCmap()[ord(c)]][0] for c in "A字"], [512, 1024])
        entries[1]["win16_advance"] = 14
        with TTFont(BytesIO(tool.build(report, payload, "Test", advance_mode="cell"))) as tt:
            self.assertEqual([tt["hmtx"][tt.getBestCmap()[ord(c)]][0] for c in "A字"], [1024, 896])
        overflow = bytes.fromhex("0001") * 16
        entries[0]["sha256"] = tool.digest(overflow)
        with self.assertRaisesRegex(ValueError, "ink exceeds"):
            tool.build(dict(report, interchange_sha256=tool.digest(overflow + bits)), overflow + bits, "Test")
