# SPDX-License-Identifier: GPL-2.0-only
"""Check audio, portable glyph inputs, and failed component replay."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fontTools.ttLib import TTLibError
from PIL import Image

from helpers import SKILLS, audio, cli, dump, fixture_font, fonts, make_audio, skill, tm

gpl = skill("build-pc98-release", "package_gpl_release")
stage = skill("build-pc98-release", "package_font_sources").stage
font_dir = SKILLS / "build-pc98-fonts"


class AssetVerification(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.plan = self.tmp / "plan.json"
        self.output = self.tmp / "out"
        saved = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), saved))

    def test_audit_wave_and_format_limits(self):
        path, track = make_audio(self.tmp, [1, 2, 3, 4])
        for fn, args in [(audio.nonnegative, (-1, "duration")), (audio.scan_wav, (path, 0))]:
            with self.assertRaises(ValueError):
                fn(*args)
        with patch.object(audio, "resolve", return_value=lambda data, width: (4, 4, 0, 4, 0, 30)):
            stats = audio.scan_wav(path)
        self.assertEqual(stats, audio.scan_wav(path))
        with patch("wave.open") as load, self.assertRaisesRegex(ValueError, "unsupported PCM"):
            load.return_value.__enter__.return_value.getnchannels.return_value = 0
            audio.scan_wav(path)
        tests: list[tuple[dict[str, Any], str]] = [
            ({"sha256": "wrong"}, "source hash"),
            ({"tail_seconds": 1}, "tail duration"),
            ({"decode_timeout_seconds": 0}, "timeout"),
            ({"expected_duration_seconds": 1}, "duration mismatch"),
        ]
        for changes, reason in tests:
            result = audio.audit_track(dict(track, **changes), self.tmp)
            self.assertIn(reason, result["problems"][0])
        (self.tmp / "ending.json").write_bytes(b"changed")
        self.assertIn("hash mismatch", audio.audit_track(track, self.tmp)["problems"][0])
        (self.tmp / "ending.json").write_bytes(b"")
        self.assertIn("empty", audio.audit_track(track, self.tmp)["problems"][0])
        path.write_bytes(path.read_bytes()[:-2])
        with self.assertRaisesRegex(ValueError, "truncated"):
            audio.scan_wav(path)
        path.write_bytes(b"not a PCM file")
        track["sha256"] = audio.sha(path)
        (self.tmp / "ending.json").write_text("test")
        track["ending_evidence"]["sha256"] = audio.sha(self.tmp / "ending.json")
        with patch.object(audio.shutil, "which", return_value=None):
            self.assertEqual(audio.audit_track(track, self.tmp)["status"], "unverified")

    def test_audio_job_validation_and_cli_errors(self):
        path, track = make_audio(self.tmp, [1, 2])
        plan = dict(format="pc98-audio-validation-v1", tracks=[track])
        for data in [{}, dict(plan, tracks=[{}]), dict(plan, tracks=[track, track])]:
            with self.assertRaises(ValueError):
                audio.audit(dump(self.plan, data))
        dump(self.plan, plan)
        with self.assertRaises(ValueError):
            audio.audit(self.plan, read_frames=-1)
        with self.assertRaises(ValueError):
            audio.audit(self.plan, decode_codec="bad")
        cli(audio.__file__, "--plan", self.plan, "--report", path, expected=2)

    def test_interchange_input_integrity(self):
        profile_path, map_path, mapping = fixture_font(self.tmp)
        with self.assertRaisesRegex(ValueError, "overwrite"):
            fonts.build(profile_path, map_path, self.tmp)
        with self.assertRaisesRegex(ValueError, "positive"):
            fonts.build(profile_path, map_path, self.output, columns=0)
        profile = tm.read_json(profile_path)
        with self.assertRaisesRegex(ValueError, "separate"):
            fonts.build(profile_path, map_path, Path(profile["sources"][0]["path"]).parent)
        stripped = dump(self.plan, dict(mapping.to_data(), entries=[]))
        with self.assertRaisesRegex(ValueError, "empty"):
            fonts.render(profile, self.tmp, stripped, 1)
        profile["glyph_sources"] = {"other": "wqy"}
        with self.assertRaisesRegex(ValueError, "outside"):
            fonts.render(profile, self.tmp, map_path, 1)
        profile["sources"][0]["font_index"] = -1
        with self.assertRaisesRegex(ValueError, "font_index"):
            fonts.render(profile, self.tmp, map_path, 1)
        profile["sources"][0].update(font_index=0, path=str(map_path))
        with (
            patch("fontTools.ttLib.TTFont", side_effect=TTLibError("bitmap")),
            self.assertRaisesRegex(ValueError, "SFNT"),
        ):
            fonts.render(profile, self.tmp, map_path, 1)
        cli(
            fonts.__file__,
            "build",
            "--profile",
            profile_path,
            "--map",
            map_path,
            "--columns",
            "0",
            "--out-dir",
            self.output,
            expected=2,
        )

    def test_reject_unregistered_font_inputs(self):
        profile_path, map_path, _ = fixture_font(self.tmp)
        forbidden = self.tmp / "unknown.img"
        forbidden.write_bytes(b"fixture")

        def stage_bad(profile):
            stage(profile_path, font_dir, self.output, map_path, profile=profile)

        for field in ["source_files", None]:
            profile = tm.read_json(profile_path)
            item = dict(path=forbidden.name, sha256=tm.digest(forbidden.read_bytes()))
            if field:
                profile["sources"][0][field] = [item]
            else:
                profile["sources"][0].update(item)
            with self.assertRaises(ValueError):
                stage_bad(profile)

    def test_reject_mismatched_interchange_during_replay(self):
        profile_path, map_path, _ = fixture_font(self.tmp)
        directory = self.tmp / "interchange"
        directory.mkdir()

        def pack(mapping=map_path):
            return stage(profile_path, font_dir, self.output, mapping, directory)

        with self.assertRaisesRegex(ValueError, "requires --map"):
            pack(None)
        with self.assertRaisesRegex(ValueError, "exactly"):
            pack()
        fonts.build(profile_path, map_path, directory)
        original = tm.read_json(directory / "glyphs.json")
        for changed, expected in [
            (dict(original, format="other"), "identity"),
            (dict(original, build_options={"source_defaults": {"bad": True}}), "defaults"),
            (dict(original, entries=[]), "glyphs differ"),
        ]:
            dump(directory / "glyphs.json", changed)
            with self.assertRaisesRegex(ValueError, expected):
                pack()
        dump(directory / "glyphs.json", original)
        with (
            patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 3, "", "replay failed")),
            self.assertRaisesRegex(ValueError, "replay failed"),
        ):
            pack()
        Image.new("1", (1, 1)).save(directory / "atlas.png")
        with self.assertRaisesRegex(ValueError, "atlas differs"):
            pack()

    def test_missing_runtime_pins_and_hash_readback(self):
        package = self.tmp / "skills/pc98-runtime/pc98_toolkit"
        package.mkdir(parents=True)
        (package / "font-requirements.in").touch()
        self.output.mkdir()
        with (
            patch.object(gpl.runtime_options, "__file__", str(package / "options.py")),
            patch.object(gpl, "copy_file"),
            self.assertRaisesRegex(gpl.ReleaseError, "dependency pins"),
        ):
            gpl.copy_options_runtime(self.output, font_dir)
        (self.output / "SHA256SUMS").touch()
        (self.output / "unexpected").touch()
        cli(gpl.__file__, "package", "--out", self.tmp / "bundle.zip", "--release-root", self.output, expected=2)
        self.assertTrue(json.loads(cli(gpl.__file__, "verify").stdout)["ok"])
