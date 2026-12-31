# SPDX-License-Identifier: GPL-2.0-only
"""Native glyph canvas round trips and distributable font bundle boundary checks."""

import json
import shutil
import tempfile
import unittest
import zipfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from helpers import SKILLS, cli, dump, fixture_font, skill
from test_font_canvas import entry, glyph
from test_font_canvas import tool as canvas

FONT = SKILLS / "build-pc98-fonts"
FONT_FILE = next(FONT.rglob("WenQuanYi*.ttf"))
PACKAGE = SKILLS / "build-pc98-release/scripts/package_gpl_release.py"
packager = skill("build-pc98-release", "package_gpl_release")


class CanvasFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.recipe = self.tmp / "recipe.json"
        self.output = self.tmp / "canvases"
        self.component = self.output / "component.json"
        self.font = dict(
            path=str(FONT_FILE),
            sha256=canvas.digest(FONT_FILE.read_bytes()),
            size_px=18,
            license="GPL-2.0-only WITH Font-exception-2.0",
            native_size_evidence="WQY 15px reference",
        )
        self.label = entry(text="日", width=32, height=32, line_height=18)
        self.spec = dict(format=canvas.RECIPE, fonts={"synthetic": self.font, "unused": {}}, entries=[self.label])

    def test_bad_tile_and_glyph_cases(self):
        cases = [
            (canvas.check_rows, ([],)),
            (canvas.check_rows, (["1"], 1, 3)),
            (canvas.check_rows, (["x"],)),
            (canvas.unpack_rows, (b"", 9, 2)),
            (canvas.split_tiles, (["1"], 2, 1)),
            (canvas.join_tiles, (b"", 1, 1, 2, 1)),
            (canvas.join_tiles, (b"", 2, 2, 1, 1)),
            (canvas.validate_glyph, (dict(glyph(), height=0),)),
            (canvas.validate_glyph, (dict(glyph(), bearing=None),)),
            (canvas.validate_glyph, (dict(glyph(), advance=-1),)),
            (canvas.compose, (entry(), {"A": glyph(advance=2.5)}, 3)),
        ]
        for fn, args in cases:
            with self.subTest(fn=fn), self.assertRaises(ValueError):
                fn(*args)
        canvas.validate_glyph(glyph(rows=()))
        for bad in (entry(align="bad"), entry(allow_ink_overlap=1), entry(line_height=16)):
            with self.assertRaises(ValueError):
                canvas.compose(bad, {"A": glyph()}, 3)

    def test_sources_and_recipe_constraints(self):
        local = Path(self.tmp / "local.ttf")
        shutil.copyfile(FONT_FILE, local)
        loaded = canvas.load_font(dict(self.font, path=local.name, raster_mode="mono"), self.tmp, ["日"])
        self.assertEqual(loaded["sha256"], self.font["sha256"])
        for source, ch in [
            (dict(self.font, sha256="0"), "日"),
            (dict(self.font, raster_mode="unknown"), "日"),
            (dict(self.font, license=""), "日"),
            (self.font, chr(0x10FFFF)),
            (dict(self.font, size_px=21), "日"),
        ]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                canvas.load_font(source, self.tmp, [ch])
        for bad in [
            {},
            dict(self.spec, entries=[self.label] * 2),
            dict(self.spec, entries=[dict(self.label, font="missing")]),
        ]:
            with self.assertRaises(ValueError):
                canvas.build(dump(self.recipe, bad), self.output)
        dump(self.recipe, self.spec)
        with self.assertRaises(ValueError):
            canvas.build(self.recipe, self.tmp)
        with (
            patch.object(Path, "read_text", return_value="invalid"),
            patch.object(canvas, "read_json", return_value=self.spec),
            self.assertRaisesRegex(ValueError, "template"),
        ):
            canvas.build(self.recipe, self.output)
        # Recipe loading can point at a real source whose path would be overwritten by a generated board.
        overlap = self.output / "board.html"
        overlap.parent.mkdir()
        shutil.copyfile(local, overlap)
        self.spec["fonts"]["synthetic"]["path"] = str(overlap)
        with self.assertRaisesRegex(ValueError, "overlap"):
            canvas.build(dump(self.recipe, self.spec), self.output)
        self.assertEqual(overlap.read_bytes(), local.read_bytes())

    def test_cli_and_reverification_declare_individual_corruptions(self):
        script = SKILLS / "compose-native-font-canvas/scripts/font_canvas.py"
        cli(script, "build", "--recipe", dump(self.recipe, self.spec), "--out", self.output)
        self.assertTrue(json.loads(cli(script, "verify", "--component", self.component).stdout)["ok"])
        data = json.loads(self.component.read_text("utf8"))
        self.assertEqual(canvas.verify(self.component)["pixels"], 1024)
        for key, error in [
            ("layout", "placement"),
            ("tiles_sha256", "tile hash"),
            ("tile_sha256", "per-tile"),
            ("canvas_sha256", "tile round trip"),
            ("png_sha256", "PNG readback"),
        ]:
            changed = deepcopy(data)
            changed["entries"][0][key] = None
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, error):
                canvas.verify(dump(self.component, changed))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            canvas.verify(dump(self.component, dict(data, entries=data["entries"] * 2)))
        cli(script, "verify", "--component", dump(self.component, {}), expected=2)

    def test_total_pixel_budget_checked_before_writes(self):
        # Isolate the aggregate budget from rasterization and per-entry shape checks.
        oversize = dict(self.spec, entries=[dict(self.label, width=16385, height=1024)])
        with patch.object(canvas, "compose", return_value=([], {})), self.assertRaisesRegex(ValueError, "pixel budget"):
            canvas.build(dump(self.recipe, oversize), self.output)
        self.assertFalse(self.output.exists())


class FontBundles(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.root / "package.zip"

    def test_expected_files_and_pinned_hashes(self):
        common = self.root / "assets/common"
        with self.assertRaisesRegex(packager.ReleaseError, "missing required"):
            packager.verify_assets(self.root)
        for relative in packager.REQUIRED:
            p = common / relative
            p.parent.mkdir(parents=True, exist_ok=True)
            p.touch()
        with self.assertRaisesRegex(packager.ReleaseError, "notice"):
            packager.verify_assets(self.root)
        (self.root / "assets/GENERIC_NOTICE.txt").touch()
        forbidden = common / "game.hdi"
        forbidden.touch()
        with self.assertRaisesRegex(packager.ReleaseError, "forbidden"):
            packager.verify_assets(self.root)
        forbidden.unlink()
        with self.assertRaisesRegex(packager.ReleaseError, "hash"):
            packager.verify_assets(self.root)

    def test_wqy_interchange_export_and_tampering(self):
        _, mapping, _ = fixture_font(self.root)
        folder = self.root / "atlas"
        builder = FONT / "scripts/build_wqy_interchange.py"
        cli(
            builder,
            "--map",
            mapping,
            "--font",
            mapping,
            "--common-root",
            FONT / "assets",
            "--out-dir",
            folder,
            expected=2,
        )
        cli(builder, "--map", mapping, "--out-dir", folder)
        cli(PACKAGE, "package", "--interchange-dir", folder, "--out", self.output)
        with zipfile.ZipFile(self.output) as z:
            self.assertFalse(z.testzip())
            self.assertIn("pc98-wqy-common-gpl/dist/pc98-wqy-glyph-interchange.bin", z.namelist())
        interchange = folder / "pc98-wqy-glyph-interchange.json"
        valid = json.loads(interchange.read_text("utf8"))
        stage = self.root / "stage"
        for change, message in [
            ({"format": "unknown"}, "unsupported"),
            ({"source_font_sha256": "x"}, "source font hash"),
            ({"interchange_sha256": "x"}, "binary hash"),
        ]:
            dump(interchange, dict(valid, **change))
            with self.assertRaisesRegex(packager.ReleaseError, message):
                packager.stage_release(FONT, stage, folder)
        interchange.unlink()
        with self.assertRaisesRegex(packager.ReleaseError, "exactly"):
            packager.stage_release(FONT, stage, folder)
        packager.stage_release(FONT, stage, None)
        self.assertTrue((stage / "BUILDING.md").is_file())

    def test_repack_validates_checksum_names_and_destination(self):
        folder = self.root / "source"
        folder.mkdir()
        file = folder / "header"
        file.write_text("fixture")
        args: list[str | Path] = ["--release-root", folder]
        commands: list[list[str | Path]] = [
            ["package"],
            ["package", "--out", self.output, "--interchange-dir", folder / "missing"],
            ["package", "--out", FONT / "would-overwrite.zip"],
            ["verify", *args],
            ["package", *args, "--out", folder / "overlap.zip"],
        ]
        for command in commands:
            cli(PACKAGE, *command, expected=2)
        for sums in ["bad  ../path", "bad  header"]:
            (folder / "SHA256SUMS").write_text(sums)
            cli(PACKAGE, "package", *args, "--out", self.output, expected=2)
        packager.write_sums(folder)
        cli(PACKAGE, "package", *args, "--out", self.output)
        with zipfile.ZipFile(self.output) as z:
            self.assertEqual(z.read("source/header"), b"fixture")
