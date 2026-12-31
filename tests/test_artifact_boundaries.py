# SPDX-License-Identifier: GPL-2.0-only
"""Regression cases for publishing and validating toolkit artifacts."""

import json
import random
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from helpers import SKILLS, cli, dump, ne_fixture, skill

ne_format = skill("build-pc98-ne-toolchain", "ne_format")
NEImage, export_strings = ne_format.NEImage, ne_format.export_strings

sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
import helpers as suite

from common.pc98_font import MappingError, decode_text, encode_text

sys.path.insert(0, str(SKILLS / "game-compression-codecs/scripts"))
import lzss_toolkit as lzss


class ArtifactBoundaryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_example_rejects_ancestor_and_probe_keeps_source_font(self):
        import run_example

        fake_repo = self.root / "checkout"
        original = fake_repo / "examples/minimal-project/source"
        original.parent.mkdir(parents=True)
        original.write_bytes(b"original")
        with patch.object(run_example, "ROOT", fake_repo), self.assertRaises(ValueError):
            run_example.run(fake_repo, SKILLS)
        self.assertEqual(original.read_bytes(), b"original")

        game, output = self.root / "game", self.root / "probe"
        game.mkdir()
        output.mkdir()
        font = output / "source.rom"
        font.write_bytes(b"font")
        exe = game / "demo.com"
        exe.write_bytes(b"fixture")
        plan = dump(
            self.root / "probe.json",
            {
                "entry": "demo.com",
                "inputs": [{"source": "demo.com", "sha256": suite.tm.digest(exe.read_bytes())}],
                "outputs": [{"path": "capture", "bytes": 1}],
                "font": {"mode": "rom", "path": str(font), "sha256": suite.tm.digest(font.read_bytes())},
            },
        )
        cli(
            SKILLS / "debug-pc98-dosbox-x/scripts/run_probe.py",
            "--plan",
            plan,
            "--game-dir",
            game,
            "--out-dir",
            output,
            "--emulator",
            exe,
            "--check",
            expected=1,
        )
        self.assertEqual(font.read_bytes(), b"font")

    def test_manifest_create_preserves_original_stream(self):
        data = suite.fixture(self.root)
        source = self.root / data["files"][0]["file"]
        before = source.read_bytes()
        cli(
            SKILLS / "build-pc98-text-toolchain/scripts/text_manifest.py",
            "create",
            "--input",
            dump(self.root / "parser.json", data),
            "--source-root",
            self.root,
            "--out",
            source,
            expected=2,
        )
        self.assertEqual(source.read_bytes(), before)

    def test_zip_outputs_and_font_sources_are_distinct_even_with_force(self):
        profile, mapping, _ = suite.fixture_font(self.root)
        data = json.loads(profile.read_bytes())
        fonts = self.root / "fonts"
        fonts.mkdir()
        source = fonts / "宋体.ttf"
        shutil.copyfile(data["sources"][0]["path"], source)
        data["sources"][0]["path"] = str(source)
        dump(profile, data)
        with self.assertRaises(ValueError):
            suite.fonts.build(profile, mapping, fonts)
        tool = SKILLS / "build-pc98-release/scripts/package_gpl_release.py"
        for target in (profile, source):
            before = target.read_bytes()
            cli(tool, "package", "--profile", profile, "--out", target, "--force", expected=2)
            self.assertEqual(target.read_bytes(), before)
        output = self.root / "fonts.zip"
        cli(tool, "package", "--profile", profile, "--out", output)
        with zipfile.ZipFile(output) as archive:
            sums = next(name for name in archive.namelist() if name.endswith("/SHA256SUMS"))
            self.assertIn("宋体.ttf", archive.read(sums).decode("utf-8"))

    def test_packager_rejects_unrelated_atlas(self):
        profile, mapping, _ = suite.fixture_font(self.root)
        glyphs = self.root / "glyphs"
        suite.fonts.build(profile, mapping, glyphs)
        Image.new("1", (1, 1)).save(glyphs / "atlas.png")
        output = self.root / "font.zip"
        cli(
            SKILLS / "build-pc98-release/scripts/package_gpl_release.py",
            "package",
            "--profile",
            profile,
            "--map",
            mapping,
            "--interchange-dir",
            glyphs,
            "--out",
            output,
            expected=2,
        )
        self.assertFalse(output.exists())

    def test_encoding_rejects_reassigned_donor_and_incompatible_codec(self):
        _, _, mapping = suite.fixture_font(self.root)
        with self.assertRaises(MappingError):
            encode_text("亜", mapping, mapping_policy="unencodable")
        with self.assertRaises(MappingError):
            encode_text("あ", mapping, fallback_encoding="utf-8")
        with self.assertRaises(MappingError):
            decode_text("あ".encode(), mapping, fallback_encoding="utf-8")
        self.assertEqual(decode_text(encode_text("中あ", mapping), mapping), "中あ")

    def test_failed_ne_report_preserves_both_inputs_and_previous_output(self):
        raw = ne_fixture()
        source = self.root / "original.ne"
        source.write_bytes(raw)
        out = self.root / "candidate.ne"
        out.write_bytes(b"previous")
        manifest = dump(self.root / "candidate.ne.report.json", export_strings(NEImage(raw), "cp932"))
        cli(
            SKILLS / "build-pc98-ne-toolchain/scripts/ne_tool.py",
            "rebuild-strings",
            "--input",
            source,
            "--manifest",
            manifest,
            "--output",
            out,
            expected=2,
        )
        self.assertEqual(out.read_bytes(), b"previous")
        self.assertEqual(source.read_bytes(), raw)

    def test_lzss_golden_tokens(self):
        for data, expected in [
            (b"ABCABCABC", "07 41 42 43 02 03"),
            (b"ABCABCXABCY", "57 41 42 43 02 00 58 06 00 59"),
            (b"A" * 19, "01 41 00 0F"),
        ]:
            self.assertEqual(lzss.compress(data, lzss.Params()), bytes.fromhex(expected))
            self.assertEqual(lzss.decompress(bytes.fromhex(expected), len(data), lzss.Params()), data)

    def test_lzss_size_window_and_ring_position(self):
        with self.assertRaises(ValueError):
            lzss.Params(n=8192)
        with self.assertRaises(ValueError):
            lzss.decompress(bytes.fromhex("01 41"), 4, lzss.Params())
        block = random.Random(78).randbytes(1000)
        for mode in ("abs", "add", "sub"):
            params = lzss.Params(r0=4078, pos_mode=mode)
            compressed = lzss.compress(block * 2, params)
            self.assertLess(len(compressed), 1500)
            self.assertEqual(lzss.decompress(compressed, 2000, params), block * 2)

    def test_a20_wrapped_file_range_and_representable_high_address(self):
        tool = SKILLS / "ida-mcp-reverse/scripts/pc98_address.py"
        result = cli(tool, "convert", "--segment", "0xffff", "--offset", "0x10")
        self.assertEqual(json.loads(result.stdout)["canonical"], "FFFF:0010")
        table = dump(
            self.root / "map.json", {"segments": [{"runtime_segment": "0xffff", "size": 32, "file_offset": 32}]}
        )
        result = cli(tool, "file-from-map", "--a20-mask", "--segment", "0", "--offset", "0", "--map", table)
        self.assertEqual(json.loads(result.stdout)["matches"][0]["file_offset"], "0x30")

    def test_capacity_report_and_binary_interval_cannot_hide_input_loss(self):
        original, rebuilt = self.root / "original", self.root / "rebuilt"
        original.mkdir()
        rebuilt.mkdir()
        source, candidate = original / "data", rebuilt / "data"
        source.write_bytes(b"ab")
        candidate.write_bytes(b"xy")
        cli(
            SKILLS / "build-pc98-release/scripts/audit_capacity.py",
            "--original-root",
            original,
            "--rebuilt-root",
            rebuilt,
            "--report",
            source,
            expected=2,
        )
        self.assertEqual(source.read_bytes(), b"ab")
        cli(
            SKILLS / "debug-pc98-dosbox-x/scripts/compare_binary_regions.py",
            source,
            candidate,
            "--start",
            5,
            "--length",
            3,
            "--expect-identical",
            expected=2,
        )
