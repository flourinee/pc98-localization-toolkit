# SPDX-License-Identifier: GPL-2.0-only
"""Exercise public validation commands without invoking a nested build or writing locks."""

import importlib.metadata
import importlib.util
import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from helpers import ROOT, dump

sys.path.insert(0, str(ROOT / "scripts"))
import check
import check_quality
import doctor
import lock_dependencies


class ScriptCommands(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))
        self.stderr = self.enterContext(redirect_stderr(io.StringIO()))

    def invoke(self, command, *args):
        path = ROOT / "scripts" / (command + ".py")
        with patch.object(sys, "argv", [str(path), *map(str, args)]), self.assertRaises(SystemExit) as result:
            runpy.run_path(str(path), run_name="__main__")
        return result.exception.code

    def test_lock_generation_selects_inputs_and_does_not_upgrade_by_default(self):
        executable = self.tmp / "tool folder/uv"
        with patch("subprocess.run") as runner:
            self.assertEqual(self.invoke("lock_dependencies", "--uv", executable), 0)
            args = [call.args[0] for call in runner.call_args_list]
            self.assertEqual([cmd[-1] for cmd in args][-2:], ["requirements.in", "requirements-dev.in"])
            for cmd in args:
                self.assertEqual(cmd[0], str(executable.resolve()))
                self.assertIn("--generate-hashes", cmd)
                self.assertNotIn("--upgrade", cmd)
                self.assertEqual(Path(cmd[cmd.index("-o") + 1]).as_posix(), cmd[-1].removesuffix(".in") + ".lock")
        with (
            patch.object(importlib.util, "find_spec", return_value=None),
            patch("shutil.which", return_value=None),
            patch.object(sys, "argv", ["lock"]),
            self.assertRaises(SystemExit) as missing,
        ):
            lock_dependencies.main()
        self.assertEqual(missing.exception.code, 2)
        with (
            patch("subprocess.run") as runner,
            patch.object(importlib.util, "find_spec", return_value=None),
            patch("shutil.which", return_value="uv-on-path"),
            patch.object(sys, "argv", ["lock", "--component", "toolkit", "--upgrade"]),
        ):
            self.assertEqual(lock_dependencies.main(), 0)
            self.assertEqual(runner.call_count, 2)
            self.assertEqual(runner.call_args.args[0][0], "uv-on-path")
            self.assertIn("--upgrade", runner.call_args.args[0])
        with (
            patch("subprocess.run") as runner,
            patch.object(importlib.util, "find_spec"),
            patch.object(sys, "argv", ["lock", "--component", "native"]),
        ):
            self.assertEqual(lock_dependencies.main(), 0)
            self.assertEqual(runner.call_count, 1)
            self.assertEqual(runner.call_args.args[0][:3], [sys.executable, "-m", "uv"])

    def test_doctor_config_shape_missing_modules_and_path_resolution(self):
        cfg = self.tmp / "cfg.json"
        header = {"format": "pc98-toolkit-local-config-v1"}
        for data, error in (
            ({}, "unsupported"),
            ({"ida": 1}, "object"),
            ({"ida": {"cli": 1}}, "ida.cli"),
            ({"ffmpeg": 4}, "strings"),
        ):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, error):
                doctor.inspect(dump(cfg, header | data if data else data))
        dump(
            cfg,
            header
            | {
                "ida": {"cli": "./missing", "python": "./missing"},
                "dosbox_x": {"executable": "emulator", "font": cfg.name},
                "ffmpeg": "unknown",
            },
        )
        with (
            patch("shutil.which", side_effect=lambda word: "emulator.exe" if word == "emulator" else None),
            patch("importlib.metadata.version", side_effect=importlib.metadata.PackageNotFoundError),
        ):
            result = doctor.inspect(cfg, True, check_ida=True)
        self.assertFalse(result["ok"])
        self.assertTrue(result["native_paths"]["dosbox_x.executable"]["exists"])
        self.assertTrue(result["native_paths"]["dosbox_x.font"]["exists"])
        self.assertFalse(result["native_paths"]["ffmpeg"]["exists"])
        self.assertIn("not found", result["ida_mcp"]["error"])
        with patch.object(doctor, "resolve_cli", return_value=cfg):
            self.assertIn("missing", doctor.inspect(cfg, instance_id="db")["ida_mcp"]["error"])
            dump(cfg, header)
            with patch.object(doctor, "check_hub", return_value={"ok": True}) as probe:
                result = doctor.inspect(cfg, ida_input=cfg)
                self.assertTrue(result["ida_mcp"]["ok"])
                self.assertEqual(probe.call_args.kwargs["expected_input"], cfg)
        self.assertEqual(self.invoke("doctor", "--config", cfg, "--require-native"), 1)
        self.assertEqual(self.invoke("doctor", "--config", self.tmp / "bad.json"), 2)
        self.assertEqual(self.invoke("doctor", "--config", cfg), 0)

    def test_quality_preserves_process_error_and_checks_flat_callers_together(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 5)) as runner:
            self.assertEqual(self.invoke("check_quality"), 5)
            runner.assert_called_once()
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as runner:
            self.assertEqual(check_quality.main(), 0)
            self.assertEqual(runner.call_count, 4)
            fmt_cmd = runner.call_args_list[0].args[0]
            self.assertEqual(fmt_cmd[2:5], ["ruff", "format", "--check"])
            lint_cmd = runner.call_args_list[1].args[0]
            self.assertEqual(lint_cmd[2:4], ["ruff", "check"])
            self.assertIn("scripts", lint_cmd)
            self.assertEqual(runner.call_args_list[2].args[0][2:], ["mypy"])
            flat = runner.call_args_list[3].args[0]
            self.assertFalse(
                {"--allow-incomplete-defs", "--no-warn-return-any", "--ignore-missing-imports"} & set(flat)
            )
            files = {Path(name).as_posix() for name in flat if name.endswith(".py")}
            self.assertTrue(
                {
                    "scripts/benchmark_native.py",
                    "tests/test_project_manifest.py",
                    "skills/build-pc98-fonts/assets/common/font_map.py",
                    "skills/build-pc98-release/scripts/project_manifest.py",
                }
                <= files
            )

    def test_check_aborts_invalid_repository_and_incomplete_deployment(self):
        report = self.tmp / "results.json"
        with patch.object(check, "validate", return_value={"ok": False}), patch.object(check, "run_command") as run:
            self.assertFalse(check.check(report))
            run.assert_not_called()
        for fail_at, missing in [("verify-install", "installed-example"), ("coverage-json", "coverage-xml")]:
            with (
                self.subTest(fail_at=fail_at),
                patch.object(check, "validate", return_value={"ok": True}),
                patch.object(
                    check, "run_command", side_effect=lambda name, *a, fail=fail_at, **kw: {"ok": name != fail}
                ) as run,
            ):
                self.assertFalse(check.check(report, coverage=True))
                self.assertNotIn(missing, [call.args[0] for call in run.call_args_list])

    def test_exact_python_gate_rejects_rounding_empty_data_and_uncovered_paths(self):
        report = self.tmp / "results.json"
        totals = {"num_statements": 100000, "num_branches": 50000, "missing_lines": 0, "missing_branches": 0}
        folder = self.tmp / "coverage"
        folder.mkdir()
        old_file = folder / ".coverage.old"
        old_file.touch()
        (folder / ".coverage.directory").mkdir()
        with (
            patch.object(check, "validate", return_value={"ok": True}),
            patch.object(check, "run_command", return_value={"ok": True}),
        ):
            self.assertFalse(check.check(report, coverage=True, require_full=True))
            self.assertFalse(old_file.exists())
            for bad in ("missing_lines", "missing_branches", "num_statements", "num_branches", ""):
                data = dict(totals)
                if bad:
                    data[bad] = int(bad.startswith("missing"))
                dump(folder / "coverage.json", {"totals": data})
                with patch.object(sys, "argv", ["check", "--report", str(report), "--require-full"]):
                    self.assertEqual(check.main(), int(bool(bad)))
                self.assertEqual(json.loads(report.read_text("utf8"))["full_python_coverage"], not bad)
            self.assertTrue(check.check(report))
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:

            def invalid_stats(*args, **kwargs):
                dump(report, [])
                return subprocess.CompletedProcess([], 0, "", "")

            run.side_effect = invalid_stats
            result = check.run_command("invalid", ["dummy"], self.tmp, unittest_report=report)
            self.assertIn("invalid unittest result", result["result_error"])
