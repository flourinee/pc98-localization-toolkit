# SPDX-License-Identifier: GPL-2.0-only
"""High-level run switches change project scope cleanly."""

import copy
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import SKILLS, cli, dump, options

sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
import helpers as suite


class WorkflowSwitchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-switches-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def config(self, skill, values, context=None):
        return dump(
            self.root / (skill + ".json"),
            {"format": options.CONFIG_FORMAT, "skill": skill, "options": values, "context": context or {}},
        )

    def translation_inputs(self, same_actor=False):
        master = suite.fixture(self.root)
        row = master["files"][0]["records"][1]
        row.update(translation_draft="Beta", translation_final="Beta")
        ledger = suite.review(row)
        if same_actor:
            ledger["review_agent"] = ledger["translation_agent"]
        return (
            dump(self.root / "text.json", master),
            dump(self.root / "terms.json", suite.term_data()),
            dump(self.root / "reviews.json", [ledger]),
        )

    def test_presets_flow_through_real_project_init_without_answering_for_author(self):
        tool = SKILLS / "pc98-runtime/pc98_options.py"
        project_tool = SKILLS / "build-pc98-release/scripts/project_manifest.py"
        for preset in ("poc", "standard", "release", "trust-ai"):
            with self.subTest(preset=preset):
                out = self.root / preset
                cli(tool, "init", "--preset", preset, "--out-dir", out)
                config = out / "project.json"
                entries = options.resolve(config)
                translation = entries["translate-pc98-text"]["options"]
                self.assertIsNone(translation["allow_localized_adaptation"])
                self.assertTrue(translation["require_independent_review"])
                self.assertEqual(translation["require_full_read"], preset == "release")
                self.assertEqual(translation["strict_anchors"], preset == "release")
                self.assertEqual(translation["local_context_mode"] == "window", preset == "poc")
                project = out / "build.json"
                cli(project_tool, "init", "--name", "story", "--manifest", project, "--config", config)
                saved = suite.projects.load(project)
                self.assertEqual(saved["project"]["evidence_policy"], "trust-ai" if preset == "trust-ai" else "strict")
                self.assertIn("review", saved["stages"])
                self.assertEqual("playtest" in saved["stages"], preset != "poc")
        out = self.root / "self"
        cli(tool, "init", "--preset", "release", "--review", "self", "--evidence-policy", "trust-ai", "--out-dir", out)
        before = (out / "project.json").read_bytes()
        cli(tool, "init", "--preset", "standard", "--out-dir", out, expected=2)
        self.assertEqual(before, (out / "project.json").read_bytes())
        release = options.resolve(out / "project.json")["build-pc98-release"]["options"]
        self.assertFalse(release["require_independent_review"])
        self.assertTrue(release["require_complete"])
        self.assertEqual(release["evidence_policy"], "trust-ai")

    def test_project_switches_override_local_values(self):
        fonts = self.config("build-pc98-fonts", {"build_both_emulator_fonts": False})
        translation = self.config("translate-pc98-text", {"translation_subagents": True})
        data = {
            "format": options.PROJECT_FORMAT,
            "skills": {"build-pc98-fonts": fonts.name, "translate-pc98-text": translation.name},
            "run_options": {"build_both_emulator_fonts": True, "translation_subagents": False},
        }
        project = dump(self.root / "project.json", data)
        entries = options.resolve(project)
        self.assertEqual(entries["build-pc98-fonts"]["execution_plan"]["emulator_font_targets"], ["np2", "dosbox-x"])
        handed = options.inherit(entries, "translate-pc98-text", "localize-game-text-two-pass")
        self.assertFalse(handed["options"]["translation_subagents"])
        data["run_options"]["extract_cg"] = "false"
        dump(project, data)
        with self.assertRaisesRegex(ValueError, "boolean"):
            options.resolve(project)

    def test_init_exposes_project_switches_and_old_project_format_still_resolves(self):
        cli(SKILLS / "pc98-runtime/pc98_options.py", "init", "--out-dir", self.root / "configs")
        project = self.root / "configs/project.json"
        data = options.read_json(project)
        self.assertEqual(set(data["run_options"]), set(options.RUN_OPTION_KEYS))
        entries = options.resolve(project)
        self.assertEqual(len(entries), 10)
        self.assertIn("build-pc98-ne-toolchain", entries)
        del data["run_options"]
        dump(project, data)
        self.assertEqual(len(options.resolve(project)), 10)

    def test_dynamic_launch_denied_when_runtime_checks_disabled_and_static_preflight_allowed(self):
        sys.path.insert(0, str(SKILLS / "debug-pc98-dosbox-x/scripts"))
        import run_probe

        game = self.root / "game"
        game.mkdir()
        executable = game / "PROBE.COM"
        executable.write_bytes(b"never executed")
        font = self.root / "font.bmp"
        font.write_bytes(b"preflight fixture")
        emulator = self.root / "emulator"
        emulator.write_bytes(b"never executed")
        plan = dump(
            self.root / "probe.json",
            {
                "entry": "PROBE.COM",
                "inputs": [{"source": "PROBE.COM", "sha256": run_probe.digest(executable)}],
                "font": {"mode": "bmp", "path": str(font), "sha256": run_probe.digest(font)},
                "outputs": [{"path": "DONE.BIN", "bytes": 4}],
            },
        )
        path = self.config("debug-pc98-dosbox-x", {"allow_runtime_checks": False}, {"probe_plan": plan.name})
        args = ("--game-dir", game, "--emulator", emulator, "--out-dir", self.root / "run", "--config", path)
        rejected = cli(SKILLS / "debug-pc98-dosbox-x/scripts/run_probe.py", *args, expected=2)
        self.assertIn("allow_runtime_checks=false", rejected.stderr)
        cli(SKILLS / "debug-pc98-dosbox-x/scripts/run_probe.py", *args, "--check")
        self.assertFalse((self.root / "run").exists())

    def test_skip_review_requires_no_ledger_but_keeps_mechanical_failures(self):
        master, terms, ledger = self.translation_inputs()
        op_report = suite.make_op_report(self.root, options.read_json(master))
        ledger.unlink()
        path = self.config(
            "translate-pc98-text",
            {"skip_second_pass_and_review": True, "translation_subagents": False, "op_report": str(op_report)},
        )
        report = self.root / "audit.json"
        script = SKILLS / "translate-pc98-text/scripts/audit_translation.py"
        cli(script, "--manifest", master, "--terminology", terms, "--report", report, "--config", path)
        result = options.read_json(report)
        self.assertTrue(result["ok"])
        self.assertEqual(result["completion_scope"], "mechanical-only")
        self.assertFalse(result["review_complete"])
        self.assertEqual(result["review_evidence"]["status"], "skipped_by_request")
        self.assertFalse(ledger.exists())
        path = self.config(
            "translate-pc98-text",
            {"skip_second_pass_and_review": True, "max_total_bytes": 0, "op_report": str(op_report)},
        )
        cli(
            script,
            "--manifest",
            master,
            "--terminology",
            terms,
            "--report",
            self.root / "failed.json",
            "--config",
            path,
            expected=1,
        )
        self.assertFalse(options.read_json(self.root / "failed.json")["mechanical"]["ok"])
        default_cfg = self.config("translate-pc98-text", {"op_report": str(op_report)})
        cli_override = self.root / "cli-skip.json"
        cli(
            script,
            "--manifest",
            master,
            "--terminology",
            terms,
            "--report",
            cli_override,
            "--config",
            default_cfg,
            "--skip-second-pass-and-review",
        )
        self.assertTrue(options.read_json(cli_override)["ok"])
        cli(
            script,
            "--manifest",
            master,
            "--terminology",
            terms,
            "--report",
            self.root / "conflict.json",
            "--config",
            default_cfg,
            "--skip-second-pass-and-review",
            "--require-independent-review",
            expected=2,
        )
        explicit_off = self.config(
            "translate-pc98-text",
            {"skip_second_pass_and_review": True, "require_independent_review": False},
        )
        self.assertFalse(options.resolve_one(explicit_off)["options"]["require_independent_review"])

    def test_no_subagents_allows_real_main_review_and_preserves_identity_gaps(self):
        master, terms, ledger = self.translation_inputs(same_actor=True)
        op_report = suite.make_op_report(self.root, options.read_json(master))
        self.assertFalse(
            suite.unified.audit(master, terms, ledger, translation_subagents=False, op_report=op_report)["ok"]
        )
        result = suite.unified.audit(
            master,
            terms,
            ledger,
            translation_subagents=False,
            require_independent_review=False,
            op_report=op_report,
        )
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["review_complete"])
        self.assertFalse(result["independent_review_complete"])
        self.assertTrue(result["independent_review_missing"])
        self.assertFalse(
            suite.unified.audit(master, terms, ledger, translation_subagents=True, require_independent_review=False)[
                "ok"
            ]
        )
        rows = options.read_json(ledger)
        rows[0]["review_agent"] = "external-human-reviewer"
        dump(ledger, rows)
        self.assertTrue(
            suite.unified.audit(master, terms, ledger, translation_subagents=False, op_report=op_report)["ok"]
        )
        rows[0]["translation_sha256"] = "0" * 64
        dump(ledger, rows)
        self.assertFalse(suite.unified.audit(master, terms, ledger, translation_subagents=False)["ok"])

    def test_actor_selection_matches_both_switches(self):
        for agents in (False, True):
            for skip in (False, True):
                entry = options.resolve(
                    self.config(
                        "translate-pc98-text", {"translation_subagents": agents, "skip_second_pass_and_review": skip}
                    )
                )["translate-pc98-text"]
                plan = entry["execution_plan"]["translation"]
                self.assertEqual(plan["draft"], "agent-selected" if agents else "main-agent")
                if skip:
                    self.assertEqual(plan["review"], "skipped")
                    self.assertEqual(plan["second_pass"], "skipped")
                    self.assertFalse(plan["require_independent_review"])
                else:
                    self.assertEqual(plan["review"], "independent-review")
                    self.assertTrue(plan["require_independent_review"])
                    self.assertEqual("review_note" in plan, not agents)

    def test_dual_fonts_need_both_target_stages_and_asset_flags_add_branches(self):
        data = suite.projects.create(
            "both fonts", "font", run_options={"build_both_emulator_fonts": True}, evidence_policy="trust-ai"
        )
        manifest = self.root / "manifest.json"
        proof = self.root / "fixture.txt"
        proof.write_text("synthetic evidence", encoding="utf-8")
        suite.projects.add_artifact(data, manifest, "proof", proof)
        for stage in ("baseline", "font", "font_np2"):
            suite.projects.set_stage(data, manifest, stage, "complete", ["proof"])
        with self.assertRaisesRegex(ValueError, "font_dosbox_x"):
            suite.projects.set_stage(data, manifest, "font_verify", "complete", ["proof"])
        for stage in ("font_dosbox_x", "font_verify", "release"):
            suite.projects.set_stage(data, manifest, stage, "complete", ["proof"])
        self.assertTrue(suite.projects.verify(data, manifest)["ready"])
        data = suite.projects.create("assets", run_options={"build_music": True, "extract_cg": True})
        self.assertIn("audio_verify", data["stages"]["release"]["depends_on"])
        self.assertIn("cg_verify", data["stages"]["release"]["depends_on"])

    def test_skipped_checks_leave_explicit_scope_and_static_dependencies(self):
        data = suite.projects.create(
            "draft", run_options={"skip_second_pass_and_review": True, "allow_runtime_checks": False}
        )
        self.assertEqual(data["stages"]["font"]["depends_on"], ["translation_gaps"])
        self.assertEqual(data["stages"]["translation_gaps"]["depends_on"], ["translate"])
        self.assertIn("parser_verify", data["stages"])
        self.assertEqual(set(data["project"]["omitted_checks"]), {"polish", "review", "playtest"})
        before = copy.deepcopy(data)
        report = suite.projects.verify(data, self.root / "manifest.json")
        self.assertEqual(data, before)
        self.assertEqual(set(report["omitted_checks"]), {"polish", "review", "playtest"})
        images = suite.projects.create("images", "images", run_options={"allow_runtime_checks": False})
        self.assertEqual(images["stages"]["release"]["depends_on"], ["image_verify"])
        self.assertNotIn("native_verify", images["stages"])
        with self.assertRaisesRegex(ValueError, "build_music"):
            suite.projects.create("music", "music", run_options={"build_music": False})

    def test_custom_asset_graph_keeps_static_audits_when_builds_are_disabled(self):
        graph = {
            "baseline": [],
            "music_rebuild": ["baseline"],
            "audio_verify": ["music_rebuild"],
            "cg_extract": ["baseline"],
            "cg_verify": ["cg_extract"],
            "release": ["audio_verify", "cg_verify"],
        }
        data = suite.projects.create(
            "existing assets", dependencies=graph, run_options={"build_music": False, "extract_cg": False}
        )
        self.assertNotIn("music_rebuild", data["stages"])
        self.assertNotIn("cg_extract", data["stages"])
        self.assertEqual(data["stages"]["audio_verify"]["depends_on"], ["baseline"])
        self.assertEqual(data["stages"]["cg_verify"]["depends_on"], ["baseline"])

    def test_custom_loader_dependencies_are_preserved_and_inapplicable_fonts_rejected(self):
        graph = {
            "baseline": [],
            "loader": ["baseline"],
            "music_rebuild": ["loader"],
            "image_rebuild": ["loader"],
            "cg_extract": ["image_rebuild"],
            "cg_verify": ["cg_extract"],
            "release": ["cg_verify"],
        }
        data = suite.projects.create(
            "custom", "images", dependencies=graph, run_options={"build_music": True, "extract_cg": True}
        )
        self.assertEqual(data["stages"]["music_rebuild"]["depends_on"], ["loader"])
        self.assertEqual(data["stages"]["cg_extract"]["depends_on"], ["image_rebuild"])
        self.assertEqual(data["stages"]["image_rebuild"]["depends_on"], ["loader"])
        self.assertIn("audio_verify", data["stages"]["release"]["depends_on"])
        with self.assertRaisesRegex(ValueError, "declared font stage"):
            suite.projects.create(
                "audio only", "music", run_options={"build_music": True, "build_both_emulator_fonts": True}
            )

    def test_hdi_release_switch_requires_static_check_before_final_runtime(self):
        plain = suite.projects.create("no HDI", run_options={"build_hdi_image": False})
        self.assertNotIn("hdi_build", plain["stages"])
        hdi = suite.projects.create("HDI", run_options={"build_hdi_image": True})
        self.assertEqual(hdi["stages"]["hdi_template"]["depends_on"], ["baseline"])
        self.assertIn("parser_verify", hdi["stages"]["hdi_build"]["depends_on"])
        self.assertIn("hdi_verify", hdi["stages"]["playtest"]["depends_on"])
        self.assertIn("hdi_verify", hdi["stages"]["release"]["depends_on"])
        offline = suite.projects.create(
            "offline HDI", run_options={"build_hdi_image": True, "allow_runtime_checks": False}
        )
        self.assertNotIn("playtest", offline["stages"])
        self.assertIn("hdi_verify", offline["stages"])
        disk_only = suite.projects.create("FDI", "disk", run_options={"build_hdi_image": False})
        self.assertEqual(disk_only["stages"]["release"]["depends_on"], ["disk_verify"])


if __name__ == "__main__":
    unittest.main()
