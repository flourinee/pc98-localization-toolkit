# SPDX-License-Identifier: GPL-2.0-only
"""Behavior of configured runs, CLI overrides, shared inheritance and portable deployment."""

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(SKILLS / "pc98-runtime"))
sys.path.insert(0, str(ROOT / "scripts"))
import install
import pc98_options as options

from helpers import cli, distribution_fixture, dump


class OptionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-options-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def config(self, skill, values=None, context=None):
        return dump(
            self.root / (skill + ".json"),
            {"format": options.CONFIG_FORMAT, "skill": skill, "options": values or {}, "context": context or {}},
        )

    def test_legacy_actions_and_list_override(self):
        path = self.config("build-pc98-text-toolchain", {"actions": ["audit"], "reserved_hex": ["FE"]})
        script = SKILLS / "build-pc98-text-toolchain/scripts/pc98_text_tool.py"
        result = cli(
            script,
            "audit",
            "--config",
            path,
            "--show-options",
            "--csv",
            self.root / "view.csv",
            "--reserved-hex",
            "AA",
            "--reserved-hex",
            "BB",
        )
        effective = json.loads(result.stdout)["effective"]
        self.assertEqual(effective["options"]["reserved_hex"], ["AA", "BB"])
        self.assertIn("retired", result.stderr)

    def test_preview_plan_and_fingerprint_use_final_overrides(self):
        path = self.config("translate-pc98-text", {"allow_localized_adaptation": False})
        script = SKILLS / "translate-pc98-text/scripts/local_model.py"
        result = cli(
            script,
            "--config",
            path,
            "--show-options",
            "--allow-localized-adaptation",
            "--batch",
            self.root,
            "--csv",
            self.root / "view.csv",
            "--out-dir",
            self.root / "run",
        )
        effective = json.loads(result.stdout)["effective"]
        self.assertTrue(effective["execution_plan"]["translation_contract"]["allow_localized_adaptation"])
        self.assertEqual(effective.pop("fingerprint"), options.fingerprint(effective))

    def test_init_preserves_existing_project_and_options(self):
        directory = self.root / "options"
        tool = SKILLS / "pc98-runtime/pc98_options.py"
        args: tuple[str | Path, ...] = ("init", "--out-dir", directory, "--skill", "translate-pc98-text")
        cli(tool, *args)
        path = directory / "translate-pc98-text.json"
        data = options.read_json(path)
        data["options"]["target_language"] = "French"
        dump(path, data)
        cli(tool, *args, expected=2)
        self.assertEqual(options.read_json(path), data)
        manifest = self.root / "existing.json"
        manifest.write_bytes(b"previous project")
        project_tool = SKILLS / "build-pc98-release/scripts/project_manifest.py"
        args = ("init", "--name", "new", "--manifest", manifest)
        cli(project_tool, *args, expected=2)
        self.assertEqual(manifest.read_bytes(), b"previous project")
        cli(project_tool, *args, "--force")
        self.assertEqual(options.read_json(manifest)["project"]["name"], "new")

    def test_invalid_types_unknown_options_and_ranges(self):
        for values in (
            {"previews": "false"},
            {"surprise": True},
            {"png_compress_level": 10},
            {"png_compress_level": True},
        ):
            with self.subTest(values=values), self.assertRaises(options.ToolkitError):
                options.resolve(self.config("rebuild-pc98-images", values))

    def test_configured_options_control_preview_outputs(self):
        from PIL import Image

        a, b = self.root / "a.png", self.root / "b.png"
        image = Image.new("P", (2, 1))
        image.putpalette([0, 0, 0, 255, 0, 0])
        image.putdata([0, 1])
        image.save(a)
        image.putpalette([0, 0, 0, 0, 255, 0])
        image.save(b)
        path = self.config("rebuild-pc98-images", {"previews": False})
        script = SKILLS / "rebuild-pc98-images/scripts/indexed_compare.py"
        out = self.root / "out"
        cli(script, a, b, "--out-dir", out, "--config", path, "--show-options")
        self.assertFalse(out.exists())
        cli(script, a, b, "--out-dir", out, "--config", path, expected=1)
        report = options.read_json(out / "comparison.json")
        self.assertEqual(report["pixel_indices"]["count"], 0)
        self.assertEqual(report["visible_rgba"]["count"], 1)
        self.assertFalse(report["palette_equal"])
        self.assertFalse((out / "before.png").exists())
        note = out / "notes.txt"
        note.write_text("keep")
        cli(script, a, b, "--out-dir", out, "--previews", expected=1)
        cli(script, a, b, "--out-dir", out, "--no-previews", expected=1)
        self.assertFalse((out / "before.png").exists())
        self.assertEqual(note.read_text(), "keep")

    def test_legacy_defaults_and_explicit_cli_override(self):
        from PIL import Image

        image = Image.new("P", (1, 1))
        image.putpalette([0, 0, 0])
        image.save(self.root / "a.png")
        script = SKILLS / "rebuild-pc98-images/scripts/indexed_compare.py"
        cli(script, self.root / "a.png", self.root / "a.png", "--out-dir", self.root / "legacy")
        self.assertTrue((self.root / "legacy/before.png").exists())
        path = self.config("rebuild-pc98-images", {"previews": False})
        cli(
            script,
            self.root / "a.png",
            self.root / "a.png",
            "--out-dir",
            self.root / "overridden",
            "--config",
            path,
            "--previews",
        )
        self.assertTrue((self.root / "overridden/before.png").exists())
        self.assertTrue(options.read_json(self.root / "overridden/comparison.json")["run_options"]["previews"])

    def test_selected_skill_resolution_and_shared_handoff(self):
        context = dump(self.root / "analysis.json", {"instance": "synthetic"})
        reverse = self.config("reverse-pc98-ida", {"connection": "cli"}, {"analysis_profile": context.name})
        images = self.config("rebuild-pc98-images")
        project = dump(
            self.root / "project.json",
            {
                "format": options.PROJECT_FORMAT,
                "skills": {"reverse-pc98-ida": reverse.name, "rebuild-pc98-images": images.name},
            },
        )
        entries = options.resolve(project)
        inherited = options.inherit(entries, "reverse-pc98-ida", "ida-mcp-reverse")
        self.assertEqual(inherited["options"]["connection"], "cli")
        self.assertEqual(inherited["context"]["analysis_profile"]["settings"], {"instance": "synthetic"})
        context.unlink()
        selected = options.resolve(project, selected=["rebuild-pc98-images"])
        with self.assertRaises(options.ToolkitError):
            options.inherit(selected, "rebuild-pc98-images", "ida-mcp-reverse")

    def test_array_paths_are_relative_to_config_and_preserve_order(self):
        path = self.config("translate-pc98-text", {"overrides": ["层一.json", "second.json"], "font_map": "map.json"})
        values = options.resolve(path)["translate-pc98-text"]["options"]
        self.assertEqual(values["overrides"], [str(self.root / "层一.json"), str(self.root / "second.json")])
        self.assertEqual(values["font_map"], str(self.root / "map.json"))

    def test_audio_plan_overrides_defaults_and_configured_context_supplies_plan(self):
        audio = self.root / "tone.wav"
        with wave.open(str(audio), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(struct.pack("<80h", *([32767] * 80)))
        evidence = self.root / "ending.json"
        evidence.write_text("{}", encoding="utf-8")

        def sha(target: Path) -> str:
            return hashlib.sha256(target.read_bytes()).hexdigest()

        track: dict[str, Any] = {
            "path": audio.name,
            "sha256": sha(audio),
            "ending": "natural",
            "expected_duration_seconds": 0.01,
            "ending_evidence": {"path": evidence.name, "sha256": sha(evidence)},
            "max_full_scale_samples": 80,
        }
        plan = dump(self.root / "audio-plan.json", {"format": "pc98-audio-validation-v1", "tracks": [track]})
        path = self.config(
            "rebuild-pc98-music", {"read_frames": 7, "max_full_scale_samples": 0}, {"audio_plan": plan.name}
        )
        script = SKILLS / "rebuild-pc98-music/scripts/audit_audio.py"
        report = self.root / "audio-report.json"
        cli(script, "--report", report, "--config", path)
        data = options.read_json(report)
        self.assertEqual(data["tracks"][0]["statistics"]["frames"], 80)
        self.assertEqual(data["tracks"][0]["statistics"]["full_scale_samples"], 80)
        self.assertEqual(data["run_options"]["read_frames"], 7)
        del track["max_full_scale_samples"]
        dump(plan, {"format": "pc98-audio-validation-v1", "tracks": [track]})
        cli(script, "--report", self.root / "clipped.json", "--config", path, expected=1)
        evidence.write_bytes(b"")
        track["ending_evidence"]["sha256"] = sha(evidence)
        track["max_full_scale_samples"] = 80
        dump(plan, {"format": "pc98-audio-validation-v1", "tracks": [track]})
        cli(script, "--report", report, "--config", path, expected=1)
        self.assertIn("ending evidence is empty", options.read_json(report)["tracks"][0]["problems"][0])

    def test_all_declared_compressed_pcm_modes_decode_completely(self):
        import imageio_ffmpeg

        sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
        import helpers as suite

        path, track = suite.make_audio(self.root, [1000, -1000] * 100)
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        flac = self.root / "audio.flac"
        subprocess.run([ffmpeg, "-v", "error", "-i", str(path), str(flac)], check=True)
        track.update(path=flac.name, sha256=suite.audio.sha(flac))
        for codec, width in (("pcm_u8", 1), ("pcm_s16le", 2)):
            with self.subTest(codec=codec):
                report = suite.audio.audit_track(track, self.root, ffmpeg, read_frames=3, decode_codec=codec)
                self.assertEqual(report["status"], "verified", report)
                self.assertEqual(report["statistics"]["sample_width"], width)
                self.assertEqual(report["statistics"]["frames"], 200)

    def test_probe_preflight_is_read_only_and_launch_honors_allow_runtime_checks(self):
        sys.path.insert(0, str(SKILLS / "debug-pc98-dosbox-x/scripts"))
        import run_probe

        game = self.root / "game"
        game.mkdir()
        program = game / "PROBE.COM"
        program.write_bytes(b"synthetic bytes, never executed")
        font = self.root / "font.bmp"
        font.write_bytes(b"synthetic font, preflight only")
        emulator = self.root / "emulator"
        emulator.write_text("never executed", encoding="utf-8")
        plan = dump(
            self.root / "probe.json",
            {
                "entry": "PROBE.COM",
                "inputs": [{"source": "PROBE.COM", "sha256": run_probe.digest(program)}],
                "font": {"path": str(font), "mode": "bmp", "sha256": run_probe.digest(font)},
                "outputs": [{"path": "DONE.BIN", "bytes": 4}],
                "cycles": 9000,
            },
        )
        path = self.config(
            "debug-pc98-dosbox-x",
            {"allow_runtime_checks": False, "cycles": 6000, "timeout_seconds": 15, "memsize": 8},
            {"probe_plan": plan.name},
        )
        script = SKILLS / "debug-pc98-dosbox-x/scripts/run_probe.py"
        args = ("--game-dir", game, "--out-dir", self.root / "run", "--emulator", emulator, "--config", path)
        cli(script, *args, "--check")
        self.assertFalse((self.root / "run").exists())
        failed = cli(script, *args, expected=2)
        self.assertIn("allow_runtime_checks=false", failed.stderr)
        job = run_probe.preflight(
            argparse.Namespace(
                plan=plan,
                game_dir=game,
                out_dir=self.root / "run",
                emulator=emulator,
                pc98_options=options.resolve(path)["debug-pc98-dosbox-x"]["options"],
            )
        )
        self.assertEqual(job["timeout"], 15)
        config = run_probe.config_text(job)
        self.assertIn("cycles=fixed 9000", config)
        self.assertIn("memsize=8", config)

    def test_capacity_binary_and_project_parameters_reach_tools(self):
        path = self.config("build-pc98-release", {"workflow": "music", "build_music": True, "max_growth": 1})
        project = self.root / "manifest.json"
        cli(
            SKILLS / "build-pc98-release/scripts/project_manifest.py",
            "init",
            "--manifest",
            project,
            "--name",
            "fixture",
            "--config",
            path,
        )
        stages = options.read_json(project)["stages"]
        self.assertIn("audio_verify", stages)
        self.assertNotIn("translate", stages)
        original, rebuilt = self.root / "original", self.root / "rebuilt"
        original.mkdir()
        rebuilt.mkdir()
        (original / "FILE").write_bytes(b"xx")
        (rebuilt / "FILE").write_bytes(b"xy")
        cli(
            SKILLS / "build-pc98-release/scripts/audit_capacity.py",
            "--original-root",
            original,
            "--rebuilt-root",
            rebuilt,
            "--config",
            path,
        )
        path = self.config("debug-pc98-dosbox-x", {"binary_start": 1, "binary_length": 1, "expect_identical": True})
        cli(
            SKILLS / "debug-pc98-dosbox-x/scripts/compare_binary_regions.py",
            original / "FILE",
            rebuilt / "FILE",
            "--config",
            path,
            expected=1,
        )

    def test_font_defaults_and_preview_columns_survive_source_packaging(self):
        sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
        import helpers as suite

        profile, mapping, _ = suite.fixture_font(self.root, multi=True)
        data = options.read_json(profile)
        data["sources"][0]["x_offset"] = 0
        dump(profile, data)
        path = self.config("build-pc98-fonts", {"columns": 1, "x_offset": 1}, {"font_profile": profile.name})
        glyphs = self.root / "glyphs"
        cli(
            SKILLS / "build-pc98-fonts/scripts/build_font_interchange.py",
            "build",
            "--map",
            mapping,
            "--out-dir",
            glyphs,
            "--config",
            path,
        )
        report = options.read_json(glyphs / "glyphs.json")
        self.assertEqual([e["x_offset"] for e in report["entries"]], [0, 1])
        from PIL import Image

        with Image.open(glyphs / "atlas.png") as atlas:
            self.assertEqual(atlas.size, (16, 32))
        archive = self.root / "fonts.zip"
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
            archive,
        )
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(self.root / "unpacked")
        portable = self.root / "unpacked/pc98-font-sources"
        cli(
            portable / "source/scripts/build_font_interchange.py",
            "build",
            "--profile",
            portable / "source/font-sources.json",
            "--map",
            portable / "source/font-map.json",
            "--out-dir",
            self.root / "rebuilt-font",
            "--columns",
            1,
        )
        for name in ("glyphs.bin", "atlas.png"):
            self.assertEqual((glyphs / name).read_bytes(), (self.root / "rebuilt-font" / name).read_bytes())

    def test_translation_encoding_budget_and_shared_inheritance(self):
        sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
        import helpers as suite

        manifest = suite.fixture(self.root)
        row = manifest["files"][0]["records"][1]
        row.update(translation_draft="Beta", translation_final="Beta")
        master = dump(self.root / "master.json", manifest)
        terms = dump(self.root / "terms.json", suite.term_data())
        ledger = dump(self.root / "reviews.json", [suite.review(row)])
        path = self.config("translate-pc98-text", {"encoding": "utf-8", "max_total_bytes": 0})
        report = self.root / "audit.json"
        cli(
            SKILLS / "translate-pc98-text/scripts/audit_translation.py",
            "--manifest",
            master,
            "--terminology",
            terms,
            "--ledger",
            ledger,
            "--report",
            report,
            "--config",
            path,
            expected=1,
        )
        result = options.read_json(report)
        self.assertEqual(result["settings"]["target_encoding"], "utf-8")
        self.assertEqual(result["settings"]["max_total_bytes"], 0)
        self.assertFalse(result["mechanical"]["ok"])
        inherited = options.inherit(options.resolve(path), "translate-pc98-text", "localize-game-text-two-pass")
        self.assertEqual(inherited["options"]["max_total_bytes"], 0)

    def test_configured_tools_work_in_partial_install_without_source_tree(self):
        target = self.root / "installed skills"
        result = install.install(ROOT, target, ["build-pc98-text-toolchain"])
        self.assertEqual(result["resources"], ["pc98-runtime"])
        self.assertFalse((target / "pc98-runtime/SKILL.md").exists())
        cli(
            target / "pc98-runtime/pc98_options.py",
            "init",
            "--skill",
            "build-pc98-text-toolchain",
            "--out-dir",
            self.root / "configs",
        )
        path = self.root / "configs/project.json"
        result = cli(
            target / "build-pc98-text-toolchain/scripts/pc98_text_tool.py",
            "audit",
            "--csv",
            "not-read.csv",
            "--config",
            path,
            "--show-options",
        )
        self.assertIn('"execution": false', result.stdout)
        self.assertTrue(install.verify(target)["ok"])
        install.uninstall(target)
        self.assertFalse((target / "pc98-runtime").exists())

    def test_old_receipt_upgrade_adds_runtime_without_archives(self):
        source = distribution_fixture(self.root)
        target = self.root / "installed"
        install.install(source, target)
        old_receipt = options.read_json(target / install.RECEIPT)
        old_receipt["format"] = "pc98-toolkit-install-v1"
        old_receipt["originals"] = {name: None for name in old_receipt["installed"]}
        del old_receipt["resources"]
        dump(target / install.RECEIPT, old_receipt)
        data = options.read_json(source / "toolkit.json")
        data["resources"] = [{"name": "pc98-runtime", "required_by": ["alpha"]}]
        dump(source / "toolkit.json", data)
        (source / "skills/pc98-runtime").mkdir()
        (source / "skills/pc98-runtime/runtime.py").write_text("# fixture\n", encoding="utf-8")
        install.install(source, target)
        self.assertTrue(install.verify(target)["ok"])
        self.assertEqual(install.receipt_for(target)["format"], "pc98-toolkit-install-v2")
        install.uninstall(target)
        self.assertFalse((target / "pc98-runtime").exists())


if __name__ == "__main__":
    unittest.main()
