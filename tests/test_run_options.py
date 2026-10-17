# SPDX-License-Identifier: GPL-2.0-only
"""Behavior of configured runs, choice reuse and portable deployment."""
import argparse
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(SKILLS / "pc98-runtime"))
sys.path.insert(0, str(ROOT / "scripts"))
import pc98_options as options
import install
from test_distribution import fixture as distribution_fixture


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def cli(script, *args, expected=0):
    result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(script), *map(str, args)],
                            capture_output=True, encoding="utf-8", cwd=ROOT)
    if result.returncode != expected:
        raise AssertionError(f"exit {result.returncode}, expected {expected}\n{result.stdout}\n{result.stderr}")
    return result


class OptionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-options-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def config(self, skill, values=None, context=None):
        return dump(self.root / (skill + ".json"), {"format": options.CONFIG_FORMAT, "skill": skill,
                    "options": values or {}, "context": context or {}})

    def confirmed(self, path, name="confirmed.json", skills_root=SKILLS):
        entries = options.resolve(path, skills_root)
        return dump(self.root / name, {"format": options.RECEIPT_FORMAT,
                    "decision": "Synthetic test choice, not a real user approval", "skills": entries})

    def test_invalid_types_unknown_options_duplicates_and_ranges(self):
        for values in ({"previews": "false"}, {"surprise": True}, {"png_compress_level": 10},
                       {"png_compress_level": True}, {"actions": ["compare", "compare"]}, {"actions": ["launch"]}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                options.resolve(self.config("rebuild-pc98-images", values))
        path = self.config("rebuild-pc98-images")
        path.write_text('{"format":"a","format":"b"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            options.resolve(path)

    def test_action_gate_and_confirmed_config_control_actual_preview_outputs(self):
        from PIL import Image
        a, b = self.root / "a.png", self.root / "b.png"
        image = Image.new("P", (2, 1)); image.putpalette([0, 0, 0, 255, 0, 0]); image.putdata([0, 1]); image.save(a)
        image.putpalette([0, 0, 0, 0, 255, 0]); image.save(b)
        path = self.config("rebuild-pc98-images", {"actions": ["compare"], "previews": False})
        receipt = self.confirmed(path)
        script = SKILLS / "rebuild-pc98-images/scripts/indexed_compare.py"
        out = self.root / "out"
        cli(script, a, b, "--out-dir", out, "--config", path, expected=2)
        self.assertFalse(out.exists())
        cli(script, a, b, "--out-dir", out, "--config", path, "--show-options")
        self.assertFalse(out.exists())
        cli(script, a, b, "--out-dir", out, "--config", path, "--confirmation", receipt, expected=2)
        report = options.read_json(out / "comparison.json")
        self.assertEqual(report["pixel_indices"]["count"], 0)
        self.assertEqual(report["visible_rgba"]["count"], 1)
        self.assertFalse(report["palette_equal"])
        self.assertFalse((out / "before.png").exists())
        path = self.config("rebuild-pc98-images", {"actions": ["export"]})
        receipt = self.confirmed(path, "disabled.json")
        denied = cli(script, a, b, "--out-dir", self.root / "denied", "--config", path, "--confirmation", receipt, expected=2)
        self.assertIn("not enabled", denied.stderr)
        self.assertFalse((self.root / "denied").exists())

    def test_legacy_defaults_and_conflicting_cli(self):
        from PIL import Image
        image = Image.new("P", (1, 1)); image.putpalette([0, 0, 0]); image.save(self.root / "a.png")
        script = SKILLS / "rebuild-pc98-images/scripts/indexed_compare.py"
        cli(script, self.root / "a.png", self.root / "a.png", "--out-dir", self.root / "legacy")
        self.assertTrue((self.root / "legacy/before.png").exists())
        path = self.config("rebuild-pc98-images", {"previews": False})
        receipt = self.confirmed(path)
        failed = cli(script, self.root / "a.png", self.root / "a.png", "--out-dir", self.root / "changed", "--config", path, "--confirmation", receipt, "--previews", expected=2)
        self.assertIn("differs", failed.stderr)
        self.assertFalse((self.root / "changed").exists())

    def test_context_changes_invalidate_only_affected_skill_and_shared_handoff(self):
        context = dump(self.root / "analysis.json", {"instance": "synthetic"})
        reverse = self.config("reverse-pc98-ida", {"connection": "cli"}, {"analysis_profile": context.name})
        images = self.config("rebuild-pc98-images")
        project = dump(self.root / "project.json", {"format": options.PROJECT_FORMAT, "skills": {
            "reverse-pc98-ida": reverse.name, "rebuild-pc98-images": images.name}})
        receipt = self.confirmed(project)
        entries = options.resolve(project)
        inherited = options.inherit(entries, receipt, "reverse-pc98-ida", "ida-mcp-reverse")
        self.assertEqual(inherited["options"]["connection"], "cli")
        self.assertEqual(inherited["context"]["analysis_profile"]["settings"], {"instance": "synthetic"})
        dump(context, {"instance": "changed"})
        with self.assertRaisesRegex(ValueError, "changed"):
            options.verify_confirmation(options.resolve(project), receipt, ["reverse-pc98-ida"])
        context.unlink()
        selected = options.resolve(project, selected=["rebuild-pc98-images"])
        options.verify_confirmation(selected, receipt)
        with self.assertRaises(ValueError):
            options.inherit(selected, receipt, "rebuild-pc98-images", "ida-mcp-reverse")

    def test_array_paths_are_relative_to_config_and_preserve_order(self):
        path = self.config("translate-pc98-text", {"overrides": ["层一.json", "second.json"], "font_map": "map.json"})
        values = options.resolve(path)["translate-pc98-text"]["options"]
        self.assertEqual(values["overrides"], [str(self.root / "层一.json"), str(self.root / "second.json")])
        self.assertEqual(values["font_map"], str(self.root / "map.json"))

    def test_audio_plan_overrides_defaults_and_changed_plan_is_rejected(self):
        audio = self.root / "tone.wav"
        with wave.open(str(audio), "wb") as stream:
            stream.setnchannels(1); stream.setsampwidth(2); stream.setframerate(8000)
            stream.writeframes(struct.pack("<80h", *([32767] * 80)))
        evidence = self.root / "ending.json"; evidence.write_text("{}", encoding="utf-8")
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        track = {"path": audio.name, "sha256": sha(audio), "ending": "natural", "expected_duration_seconds": .01,
                 "ending_evidence": {"path": evidence.name, "sha256": sha(evidence)}, "max_full_scale_samples": 80}
        plan = dump(self.root / "audio-plan.json", {"format": "pc98-audio-validation-v1", "tracks": [track]})
        path = self.config("rebuild-pc98-music", {"actions": ["audit"], "read_frames": 7, "max_full_scale_samples": 0}, {"audio_plan": plan.name})
        receipt = self.confirmed(path)
        script = SKILLS / "rebuild-pc98-music/scripts/audit_audio.py"
        report = self.root / "audio-report.json"
        cli(script, "--plan", plan, "--report", report, "--config", path, "--confirmation", receipt)
        data = options.read_json(report)
        self.assertEqual(data["tracks"][0]["statistics"]["frames"], 80)
        self.assertEqual(data["tracks"][0]["statistics"]["full_scale_samples"], 80)
        self.assertEqual(data["run_options"]["read_frames"], 7)
        del track["max_full_scale_samples"]
        dump(plan, {"format": "pc98-audio-validation-v1", "tracks": [track]})
        failed = cli(script, "--plan", plan, "--report", self.root / "stale.json", "--config", path, "--confirmation", receipt, expected=2)
        self.assertIn("changed", failed.stderr)
        self.assertFalse((self.root / "stale.json").exists())
        receipt = self.confirmed(path, "new.json")
        cli(script, "--plan", plan, "--report", self.root / "clipped.json", "--config", path, "--confirmation", receipt, expected=1)

    def test_all_declared_compressed_pcm_modes_decode_completely(self):
        import imageio_ffmpeg
        sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
        import test_pc98_suite as suite
        path, track = suite.AudioTests().make_audio(self.root, [1000, -1000] * 100)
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

    def test_cli_confirmation_is_explicit_immutable_and_verification_read_only(self):
        script = SKILLS / "pc98-runtime/pc98_options.py"
        path = self.config("rebuild-pc98-images", {"actions": ["compare"]})
        receipt = self.root / "choice.json"
        cli(script, "show", "--config", path)
        self.assertFalse(receipt.exists())
        cli(script, "confirm", "--config", path, "--confirmation", receipt, "--decision", "Synthetic test fixture choice")
        before = receipt.read_bytes()
        cli(script, "verify", "--config", path, "--confirmation", receipt)
        self.assertEqual(receipt.read_bytes(), before)
        cli(script, "confirm", "--config", path, "--confirmation", receipt, "--decision", "Cannot overwrite history", expected=2)
        self.assertEqual(receipt.read_bytes(), before)

    def test_probe_preflight_is_read_only_and_launch_requires_enabled_action(self):
        sys.path.insert(0, str(SKILLS / "debug-pc98-dosbox-x/scripts"))
        import run_probe
        game = self.root / "game"; game.mkdir()
        program = game / "PROBE.COM"; program.write_bytes(b"synthetic bytes, never executed")
        font = self.root / "font.bmp"; font.write_bytes(b"synthetic font, preflight only")
        emulator = self.root / "emulator"; emulator.write_text("never executed", encoding="utf-8")
        plan = dump(self.root / "probe.json", {"entry": "PROBE.COM", "inputs": [{"source": "PROBE.COM", "sha256": run_probe.digest(program)}],
                    "font": {"path": str(font), "mode": "bmp", "sha256": run_probe.digest(font)},
                    "outputs": [{"path": "DONE.BIN", "bytes": 4}], "cycles": 9000})
        path = self.config("debug-pc98-dosbox-x", {"actions": ["preflight"], "cycles": 6000, "timeout_seconds": 15, "memsize": 8}, {"probe_plan": plan.name})
        receipt = self.confirmed(path)
        script = SKILLS / "debug-pc98-dosbox-x/scripts/run_probe.py"
        args = ("--plan", plan, "--game-dir", game, "--out-dir", self.root / "run", "--emulator", emulator, "--config", path, "--confirmation", receipt)
        cli(script, *args, "--check")
        self.assertFalse((self.root / "run").exists())
        failed = cli(script, *args, expected=2)
        self.assertIn("not enabled: probe", failed.stderr)
        job = run_probe.preflight(argparse.Namespace(plan=plan, game_dir=game, out_dir=self.root / "run", emulator=emulator,
                     pc98_options=options.resolve(path)["debug-pc98-dosbox-x"]["options"]))
        self.assertEqual(job["timeout"], 15)
        config = run_probe.config_text(job)
        self.assertIn("cycles=fixed 9000", config)
        self.assertIn("memsize=8", config)

    def test_capacity_binary_and_project_parameters_reach_tools(self):
        path = self.config("build-pc98-release", {"workflow": "music", "build_music": True, "max_growth": 1})
        receipt = self.confirmed(path)
        project = self.root / "manifest.json"
        cli(SKILLS / "build-pc98-release/scripts/project_manifest.py", "init", "--manifest", project, "--name", "fixture", "--config", path, "--confirmation", receipt)
        stages = options.read_json(project)["stages"]
        self.assertIn("audio_verify", stages)
        self.assertNotIn("translate", stages)
        original, rebuilt = self.root / "original", self.root / "rebuilt"; original.mkdir(); rebuilt.mkdir()
        (original / "FILE").write_bytes(b"x"); (rebuilt / "FILE").write_bytes(b"xy")
        cli(SKILLS / "build-pc98-release/scripts/audit_capacity.py", "--original-root", original, "--rebuilt-root", rebuilt, "--config", path, "--confirmation", receipt)
        path = self.config("debug-pc98-dosbox-x", {"binary_start": 1, "binary_length": 1, "expect_identical": True})
        receipt = self.confirmed(path, "binary-confirmed.json")
        cli(SKILLS / "debug-pc98-dosbox-x/scripts/compare_binary_regions.py", original / "FILE", rebuilt / "FILE", "--config", path, "--confirmation", receipt, expected=1)

    def test_font_defaults_and_preview_columns_survive_source_packaging(self):
        sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
        import test_pc98_suite as suite
        profile, mapping, _ = suite.FontReleaseTests().fixture_font(self.root, multi=True)
        # An explicit source x offset wins over the configured fallback.
        data = options.read_json(profile); data["sources"][0]["x_offset"] = 0; dump(profile, data)
        path = self.config("build-pc98-fonts", {"columns": 1, "x_offset": 1}, {"font_profile": profile.name})
        receipt = self.confirmed(path)
        glyphs = self.root / "glyphs"
        cli(SKILLS / "build-pc98-fonts/scripts/build_font_interchange.py", "build", "--profile", profile, "--map", mapping, "--out-dir", glyphs, "--config", path, "--confirmation", receipt)
        report = options.read_json(glyphs / "glyphs.json")
        self.assertEqual([e["x_offset"] for e in report["entries"]], [0, 1])
        from PIL import Image
        with Image.open(glyphs / "atlas.png") as atlas:
            self.assertEqual(atlas.size, (16, 32))
        archive = self.root / "fonts.zip"
        cli(SKILLS / "build-pc98-release/scripts/package_gpl_release.py", "package", "--profile", profile, "--map", mapping, "--interchange-dir", glyphs, "--out", archive)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(self.root / "unpacked")
        portable = self.root / "unpacked/pc98-font-sources"
        cli(portable / "source/scripts/build_font_interchange.py", "build", "--profile", portable / "source/font-sources.json", "--map", portable / "source/font-map.json", "--out-dir", self.root / "rebuilt-font", "--columns", 1)
        for name in ("glyphs.bin", "atlas.png"):
            self.assertEqual((glyphs / name).read_bytes(), (self.root / "rebuilt-font" / name).read_bytes())

    def test_translation_encoding_budget_and_shared_inheritance(self):
        sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
        import test_pc98_suite as suite
        manifest = suite.fixture(self.root)
        row = manifest["files"][0]["records"][1]
        row.update(translation_draft="Beta", translation_final="Beta")
        master = dump(self.root / "master.json", manifest)
        terms = dump(self.root / "terms.json", suite.term_data())
        ledger = dump(self.root / "reviews.json", [suite.review(row)])
        path = self.config("translate-pc98-text", {"encoding": "utf-8", "max_total_bytes": 0, "actions": ["audit"]})
        receipt = self.confirmed(path)
        report = self.root / "audit.json"
        cli(SKILLS / "translate-pc98-text/scripts/audit_translation.py", "--manifest", master,
            "--terminology", terms, "--ledger", ledger, "--report", report, "--config", path, "--confirmation", receipt, expected=1)
        result = options.read_json(report)
        self.assertEqual(result["settings"]["target_encoding"], "utf-8")
        self.assertEqual(result["settings"]["max_total_bytes"], 0)
        self.assertFalse(result["mechanical"]["ok"])
        inherited = options.inherit(options.resolve(path), receipt, "translate-pc98-text", "localize-game-text-two-pass")
        self.assertEqual(inherited["options"]["max_total_bytes"], 0)

    def test_configured_tools_work_in_partial_install_without_source_tree(self):
        target = self.root / "installed skills"
        result = install.install(ROOT, target, ["build-pc98-text-toolchain"])
        self.assertEqual(result["resources"], ["pc98-runtime"])
        self.assertFalse((target / "pc98-runtime/SKILL.md").exists())
        cli(target / "pc98-runtime/pc98_options.py", "init", "--skill", "build-pc98-text-toolchain", "--out-dir", self.root / "configs")
        path = self.root / "configs/project.json"
        receipt = self.confirmed(path, skills_root=target)
        result = cli(target / "build-pc98-text-toolchain/scripts/pc98_text_tool.py", "audit", "--csv", "not-read.csv", "--config", path, "--confirmation", receipt, "--show-options")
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
