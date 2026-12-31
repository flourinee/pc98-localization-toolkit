# SPDX-License-Identifier: GPL-2.0-only
"""Exercise command resolution with explicit CLI options and stored project defaults."""

import argparse
import json
import runpy
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from helpers import SKILLS, RuntimeCase, cli_run, dump

from pc98_toolkit import options as opts
from pc98_toolkit.cli_options import parse_bound
from pc98_toolkit.errors import ToolkitError


class OptionContracts(RuntimeCase):
    skill = "build-pc98-release"
    translation = "translate-pc98-text"
    debugger = "debug-pc98-dosbox-x"

    def test_nested_commands_keep_the_outer_catalog_binding_and_reject_missing_configs(self):
        parser = opts.ConfiguredParser()
        parent = parser.add_subparsers(dest="action", required=True).add_parser("init")
        child = parent.add_subparsers(dest="format", required=True).add_parser("json")
        child.add_argument("--workflow", required=True)
        child.add_argument("--stages-file", type=Path)
        config = self.config(self.skill, options={"workflow": "font"})
        argv = ["init", "json", "--config", str(config)]
        args = opts.configured_args(parser, self.skill, "project_manifest.py", argv)
        self.assertEqual((args.action, args.format, args.workflow), ("init", "json", "font"))
        errors = StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as failure:
            opts.configured_args(
                parser, self.skill, "project_manifest.py", [*argv[:-1], str(self.root / "missing.json")]
            )
        self.assertEqual(failure.exception.code, 2)
        self.assertIn("missing.json", errors.getvalue())

    def config(self, skill, **fields):
        return dump(self.root / "config", dict(format=opts.CONFIG_FORMAT, skill=skill, **fields))

    def test_marker_and_legacy_options(self):
        path = self.root / "master"
        self.assertFalse(opts.project_vcs_enabled(path))
        dump(self.root / opts.PROJECT_VCS_STATE, {})
        with self.assertRaisesRegex(ValueError, "marker"):
            opts.project_vcs_enabled(path)
        with self.assertRaisesRegex(ValueError, "boolean"):
            opts.validate_review_options({"require_two_pass": 1})
        self.assertEqual(opts.execution_plan({"options": {"build_hdi_image": False}}), {"hdi_image": "not-requested"})
        with redirect_stderr(StringIO()) as log:
            entry = opts.resolve_one(
                self.config(self.debugger, options={"actions": ["legacy"]}, context={"probe_plan": "not-created-yet"})
            )
        self.assertNotIn("actions", entry["options"])
        self.assertIn("retired", log.getvalue())
        self.assertNotIn("sha256", entry["context"]["probe_plan"])

    def test_invalid_catalog_and_project(self):
        with self.assertRaisesRegex(ValueError, "skill name"):
            opts.catalog("../skill")
        dump(self.root / "dummy/config/options.json", {"skill": "other"})
        with self.assertRaisesRegex(ValueError, "catalog"):
            opts.catalog("dummy", self.root)
        for bad in ({}, {"format": opts.CONFIG_FORMAT, "options": []}, {"format": opts.CONFIG_FORMAT}):
            with self.assertRaises(ToolkitError):
                opts.resolve_one(dump(self.root / "test", bad))
        self.config(self.debugger)
        with self.assertRaisesRegex(ToolkitError, "absent"):
            opts.resolve(self.root / "config", selected=[self.skill])
        project = dict(format=opts.PROJECT_FORMAT, skills={self.skill: "config"})
        for invalid in (
            json.loads("[]"),
            {},
            dict(project, translation_options={"not-a-field": 0}),
            dict(project, skills={self.skill: None}),
            project,
        ):
            with self.assertRaises(ToolkitError):
                opts.resolve(dump(self.root / "project", invalid))
        with self.assertRaisesRegex(ValueError, "absent"):
            opts.resolve(self.root / "project", selected=[self.translation])

    def test_cli_precedence_with_list_and_null(self):
        parser = opts.ConfiguredParser()
        parser.add_argument("--ignore-field", type=str, action="append")
        parser.add_argument("--base-ignore-field", type=str, action="append")
        parser.add_argument("--compare-addresses", action="store_true")
        parser.add_argument("--compare-text", action="store_true")
        config = self.config(self.debugger, options={"ignore_fields": ["first"]})

        def resolve(*args):
            return opts.configured_args(
                parser, self.debugger, "compare_event_traces.py", ["--config", str(config), *args]
            )

        self.assertEqual(resolve().ignore_field, ["first"])
        result = resolve("--ignore-field", "second", "--compare-text")
        self.assertEqual(result.pc98_options["ignore_fields"], ["second"])
        self.assertTrue(result.pc98_options["compare_text"])
        for action in ("--show-options", "--help"):
            with self.assertRaises(SystemExit) as status, redirect_stdout(StringIO()) as out:
                resolve(action)
            self.assertEqual(status.exception.code, 0)
            self.assertTrue(out.getvalue())
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            opts.configured_args(parser, self.debugger, "compare_event_traces.py", ["--show-options"])
        parser = opts.ConfiguredParser()
        parser.add_argument("--capacity-bytes", type=int)
        parser.add_argument("--max-growth", type=int)
        parser.add_argument("--allocation-unit", type=int)
        parser.add_argument("--fixed-overhead", type=int)
        args = opts.configured_args(parser, self.skill, "audit_capacity.py", ["--config", str(self.config(self.skill))])
        self.assertEqual(args.max_growth, args.pc98_options["max_growth"])

    def test_context_binding_does_not_apply_tool_execution_policy(self):
        parser = opts.ConfiguredParser()
        parser.add_argument("--pair", nargs=2)
        parser.add_argument("--flag", action="store_true")
        verify = parser.add_subparsers(dest="command").add_parser("verify")
        verify.add_argument("--profile", type=Path)
        src, other = dump(self.root / "one", {}), dump(self.root / "two", {"mode": 2})
        config = self.config(self.skill, options={"font_sources": "profile"}, context={"font_profile": str(src)})

        def resolve(*args):
            return opts.configured_args(
                parser,
                self.skill,
                "package_gpl_release.py",
                ["--config", str(config), "--pair", "a", "verify", "--flag", "verify", *args],
            )

        self.assertEqual(resolve().profile, src.resolve())
        self.assertEqual(resolve("--profile", str(other)).pc98_context["font_profile"]["settings"], {"mode": 2})
        self.config(self.skill, options={"font_sources": "none"})
        self.assertEqual(resolve().pc98_options["font_sources"], "none")
        self.config(self.debugger, options={"allow_runtime_checks": False})
        args = opts.configured_args(opts.ConfiguredParser(), self.debugger, "run_probe.py", ["--config", str(config)])
        self.assertFalse(args.pc98_options["allow_runtime_checks"])
        with self.assertRaises(TypeError):
            parse_bound(argparse.ArgumentParser(), [], "run_probe.py", {}, {})

    def test_font_source_policy_runs_only_at_the_packager_execution_boundary(self):
        script = SKILLS / self.skill / "scripts/package_gpl_release.py"
        profile = dump(self.root / "profile.json", {})
        for mode, extra in (("none", []), ("profile", []), ("wqy", ["--profile", str(profile)])):
            with self.subTest(mode=mode):
                config = self.config(self.skill, options={"font_sources": mode})
                result = cli_run(script, "verify", "--config", config, *extra, expected=2)
                self.assertIn("font_sources must match", result.stderr)
                shown = cli_run(script, "verify", "--config", config, *extra, "--show-options")
                self.assertFalse(json.loads(shown.stdout)["execution"])
        config = self.config(self.skill, options={"font_sources": "none"})
        result = cli_run(script, "verify", "--config", config, "--release-root", self.root, expected=2)
        self.assertIn("--release-root requires", result.stderr)

    def test_packager_positional_commands_share_context_and_respect_explicit_profile(self):
        script = SKILLS / self.skill / "scripts/package_gpl_release.py"
        first = dump(self.root / "one.json", {"id": 1})
        second = dump(self.root / "two.json", {"id": 2})
        config = self.config(self.skill, options={"font_sources": "profile"}, context={"font_profile": str(first)})
        for command in ("verify", "package"):
            failure = cli_run(script, command, "--config", config, expected=2)
            self.assertIn("expected nonempty pc98-font-sources-v1", failure.stderr)
            shown = cli_run(script, "--config", config, "--profile", second, command, "--show-options")
            context = json.loads(shown.stdout)["effective"]["context"]
            self.assertEqual(context["font_profile"]["settings"], {"id": 2})

    def test_command_selection_typed_lists_and_parser_reuse_after_errors(self):
        parser = opts.ConfiguredParser()
        parser.add_argument("--pair", nargs=2)
        commands = parser.add_subparsers(dest="operation", required=True)
        build = commands.add_parser("build")
        verify = commands.add_parser("verify")
        self.assertIsInstance(build, opts.ConfiguredParser)
        required = build.add_argument("--profile", type=Path, required=True)
        repeat = build.add_argument("--item", type=Path, action="append")
        build.set_defaults(item=[Path("original")])
        verify.add_argument("--item", action="append", default=[])
        tools = {
            "work:build": {"arguments": {"item": "paths"}, "context": {"profile": "profile"}},
            "work:verify": {"arguments": {"item": "names"}},
        }
        entry = {"options": {"paths": ["file"], "names": ["name"]}, "context": {"profile": {"path": "config"}}}

        def parse(*args):
            return parse_bound(parser, ["--pair", "verify", "x", *args], "work", tools, entry)

        args, tool = parse("build")
        self.assertEqual(tool, tools["work:build"])
        self.assertEqual((args.item, args.profile), ([Path("file")], Path("config")))
        override, _ = parse("build", "--item=a", "--item", "b", "--profile", "explicit")
        self.assertEqual((override.item, override.profile), ([Path("a"), Path("b")], Path("explicit")))
        other, _ = parse("verify")
        self.assertEqual(other.item, ["name"])
        self.assertFalse(hasattr(other, "profile"))
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            parse("build", "--bad-flag")
        self.assertTrue(required.required)
        self.assertIsNone(required.default)
        self.assertEqual(repeat.default, [Path("original")])
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            opts.configured_args(parser, "demo", "work", ["build"])
        plain = opts.configured_args(parser, "demo", "work", ["verify"])
        plain.item.append("later")
        self.assertEqual(opts.configured_args(parser, "demo", "work", ["verify"]).item, [])

    def test_legacy_options_entrypoint_and_error_reporting(self):
        script = SKILLS / "pc98-runtime/pc98_options.py"
        with self.assertRaisesRegex(AssertionError, "exit 2, expected 0"):
            cli_run(script, "show")
        with (
            patch.object(sys, "argv", [str(script), "--help"]),
            redirect_stdout(StringIO()) as out,
            self.assertRaises(SystemExit) as status,
        ):
            runpy.run_path(str(script), run_name="__main__")
        self.assertEqual(status.exception.code, 0)
        self.assertIn("usage", out.getvalue())

    def test_shared_handoffs_and_no_overwrite(self):
        project = self.root / "options" / "project.json"
        self.cli("options", "init", "--out-dir", project.parent)
        self.cli("options", "init", "--out-dir", project.parent, expected=2)
        report = self.cli("options", "show", "--config", project, "--skill", self.debugger)
        self.assertEqual(list(json.loads(report)["skills"]), [self.debugger])
        args = ["options", "inherit", "--config", project, "--shared", "localize-game-text-two-pass"]
        self.cli(*args, expected=2)
        result = json.loads(self.cli(*args, "--skill", self.translation))
        self.assertEqual(result["from_skill"], self.translation)
