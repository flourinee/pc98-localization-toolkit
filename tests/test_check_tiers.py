# SPDX-License-Identifier: GPL-2.0-only
"""Check selection, result accounting and the public verification commands."""

import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import fast_suite

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check
import run_unittests
from run_unittests import case_ids

from pc98_toolkit.io import atomic_json, fingerprint


class TierTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.report = self.folder / "report.json"

    def test_fast_is_a_nonempty_unique_subset_of_normal_discovery(self):
        loader = unittest.TestLoader()
        fast = list(case_ids(loader.discover(str(ROOT / "tests"), pattern="fast_suite.py")))
        all_ids = list(case_ids(loader.discover(str(ROOT / "tests"))))
        self.assertFalse(loader.errors)
        self.assertEqual(len(fast), len(set(fast)))
        self.assertTrue(set(fast) < set(all_ids))
        modules = {name.split(".")[0] for name in fast}
        self.assertTrue({"test_op_static", "test_schema_contracts", "test_spec_text"} <= modules)
        self.assertFalse({"test_distribution", "test_project_vcs", "test_translation_exchange"} & modules)
        with (
            patch.object(loader, "loadTestsFromName", return_value=unittest.TestSuite()),
            self.assertRaisesRegex(ValueError, "Empty fast suite"),
        ):
            fast_suite.load_tests(loader, unittest.TestSuite(), None)

    def test_fast_only_runs_the_selected_suite_and_propagates_failure(self):
        with (
            patch.object(check, "validate") as validate,
            patch.object(check, "run_command", return_value={"ok": False}) as run,
        ):
            self.assertFalse(check.check(self.report, tier="fast"))
            validate.assert_not_called()
            run.assert_called_once()
            self.assertIn("fast_suite.py", run.call_args.args[1])
            report = json.loads(self.report.read_text("utf8"))
            self.assertEqual(report["tier"], "fast")
            self.assertFalse(report["ok"])
            self.assertGreaterEqual(report["elapsed_seconds"], 0)

    def test_fast_refuses_coverage_and_uses_an_independent_default_report(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            check.check(self.report, tier="fast", require_full=True)
        argv = ["check", "--tier", "fast"]
        for flag in (["--coverage"], ["--require-full"], ["--merge-coverage", "other"]):
            with (
                patch.object(sys, "argv", argv + flag),
                redirect_stderr(StringIO()),
                self.assertRaises(SystemExit) as error,
            ):
                check.main()
            self.assertEqual(error.exception.code, 2)
        with patch.object(sys, "argv", argv), patch.object(check, "check", return_value=True) as run:
            self.assertEqual(check.main(), 0)
            self.assertEqual(run.call_args.args[0], ROOT / ".artifacts/checks/fast/report.json")

    def test_two_processes_cover_exactly_the_serial_inventory(self):
        python = [sys.executable, "-X", "utf8", "-B"]
        stats = self.folder / "unittests.json"
        for name in ("first", "second"):
            (self.folder / f"test_{name}.py").write_text(
                "import unittest\nclass Sample(unittest.TestCase):\n"
                "    def test_left(self): pass\n    def test_right(self): pass\n",
                encoding="utf8",
            )
        with redirect_stdout(StringIO()):
            serial = check.run_tests(python, self.folder, "test_*.py", start=self.folder)
            expected = json.loads(stats.read_text("utf8"))
            parallel = check.run_tests(python, self.folder, "test_*.py", jobs=2, start=self.folder)
        self.assertTrue(serial["ok"] and parallel["ok"], parallel)
        self.assertEqual(parallel["counts"], serial["counts"])
        actual = json.loads(stats.read_text("utf8"))
        self.assertCountEqual(actual["executed_ids"], expected["executed_ids"])
        self.assertEqual(actual["discovery_sha256"], expected["discovery_sha256"])
        self.assertEqual(len(parallel["workers"]), 2)
        for worker in parallel["workers"]:
            self.assertEqual(worker["counts"]["tests"], 2)
            selection = json.loads((self.folder / (worker["name"] + ".json")).read_text("utf8"))
            self.assertEqual(len({name.split(".")[0] for name in selection["executed_ids"]}), 1)
            self.assertTrue((self.folder / (worker["name"] + ".txt")).is_file())
        argv = ["runner", "--start", "tests", "--pattern", "test_*.py", "--report", str(stats), "--shard", "2", "2"]
        with patch.object(sys, "argv", argv), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as status:
            run_unittests.main()
        self.assertEqual(status.exception.code, 2)

    def test_worker_failure_cannot_reuse_a_previous_success(self):
        stamp = self.folder / "unittests.json"
        stamp.write_text('{"ok":true}', encoding="utf8")
        failure = {"ok": False, "skipped_tests": True}
        with patch.object(check, "run_command", return_value=failure):
            result = check.run_tests(["python"], self.folder, "test_*.py", jobs=2)
        self.assertFalse(result["ok"])
        self.assertTrue(result["skipped_tests"])
        self.assertFalse(stamp.exists())

    def test_inconsistent_missing_and_duplicate_ids_fail_even_with_successful_counts(self):
        counts = dict.fromkeys(check.COUNT_KEYS, 0)
        counts["tests"] = 1
        workers = [dict(name=name, ok=True, counts=counts, skipped_tests=False) for name in ("a", "b")]
        for ids, inventory in (
            (["a", "b"], ["a", "b", "lost"]),
            (["a", "a"], ["a", "a"]),
            (["a", "b"], ["a", "b"]),
            (["a", ""], ["", "a"]),
        ):
            with self.subTest(ids=ids, inventory=inventory):
                for label, name in zip(("a", "b"), ids, strict=True):
                    digest = fingerprint(inventory)
                    if ids == inventory and name == "b":
                        digest = "different discovery"
                    atomic_json(self.folder / (label + ".json"), {"executed_ids": [name], "discovery_sha256": digest})
                with patch.object(check, "run_command", side_effect=workers), redirect_stdout(StringIO()):
                    result = check.run_tests(["python"], self.folder, "test_*.py", jobs=2)
                self.assertFalse(result["ok"])
                self.assertIn("result_error", result)

    def test_integration_retains_all_self_tests_and_the_install_lifecycle(self):
        with (
            patch("os.cpu_count", return_value=16),
            patch.object(check, "validate", return_value={"ok": True}),
            patch.object(check, "run_tests", return_value={"ok": True}) as tests,
            patch.object(check, "run_command", return_value={"ok": True}) as run,
        ):
            self.assertTrue(check.check(self.report, tier="integration"))
            self.assertEqual(tests.call_args.args[-2:], ("test_*.py", 4))
            self.assertEqual(
                [call.args[0] for call in run.call_args_list],
                [
                    "compression",
                    "font-adapter",
                    "wqy-sources",
                    "install-smoke",
                    "verify-install",
                    "installed-example",
                    "uninstall-smoke",
                ],
            )
            self.assertTrue(check.check(self.report))
            self.assertEqual(tests.call_args.args[-2:], ("test_*.py", 1))
        for tier, jobs in (("integration", 0), ("fast", 2)):
            with self.assertRaisesRegex(ValueError, "worker"):
                check.check(self.report, tier=tier, jobs=jobs)

    def test_full_reuses_coverage_native_and_release_checks_in_a_disposable_directory(self):
        revision = {"revision": "abc", "dirty": False}
        calls = {}

        def capture(label, command, logs, **kwargs):
            calls[label] = command
            if label == "coverage-json":
                atomic_json(Path(command[-1]), {"totals": {"num_statements": 5, "num_branches": 2}})
            if label == "coverage-xml":
                Path(command[-1]).write_text("<coverage/>", encoding="utf8")
            return {"ok": True, "name": label}

        with (
            patch.object(check, "validate", return_value={"ok": True}),
            patch.object(check, "source_git", return_value=revision),
            patch.object(check, "run_command", side_effect=capture),
            patch.object(sys, "argv", ["check", "--tier", "full", "--jobs", "1", "--report", str(self.report)]),
        ):
            self.assertEqual(check.main(), 0)
        report = json.loads(self.report.read_text("utf8"))
        self.assertEqual(report["tier"], "full")
        self.assertEqual(report["source_git"], revision)
        self.assertIn("coverage", calls["unittests"])
        self.assertIn("test_*.py", calls["unittests"])
        self.assertEqual(
            list(calls)[-7:],
            ["quality", "dependencies", "example", "build-native", "check-native", "build-release", "verify-release"],
        )
        native = Path(calls["build-native"][-1])
        release = Path(calls["build-release"][-1])
        self.assertEqual(Path(calls["check-native"][-1]), native / "package/native-manifest.json")
        self.assertEqual(Path(calls["verify-release"][-1]), release)
        self.assertEqual(release.parent, native.parent)
        self.assertFalse(release.parent.exists())

    def test_acceptance_stops_after_failed_build_and_removes_staging(self):
        def fail_native(label, command, logs):
            if label == "build-native":
                Path(command[-1]).mkdir()
            return dict(name=label, ok=label != "build-native")

        with patch.object(check, "run_command", side_effect=fail_native) as run:
            entries = check.acceptance_checks(["python"], self.folder)
        self.assertFalse(entries[-1]["ok"])
        self.assertEqual(entries[-1]["name"], "build-native")
        self.assertFalse(Path(run.call_args.args[1][-1]).parent.exists())

    def test_full_rejects_dirty_checkout_stale_coverage_and_source_drift(self):
        clean = {"revision": "abc", "dirty": False}
        with (
            patch.object(check, "validate", return_value={"ok": True}),
            patch.object(check, "integration_checks", return_value=[{"ok": True}]) as integration,
            patch.object(check, "acceptance_checks", return_value=[{"ok": True}]) as acceptance,
            patch.object(check, "source_git", return_value=dict(clean, dirty=True)) as git,
            redirect_stderr(StringIO()),
        ):
            with self.assertRaisesRegex(ValueError, "unknown check tier"):
                check.check(self.report, tier="invalid")
            self.assertFalse(check.check(self.report, tier="full"))
            integration.assert_not_called()
            git.return_value = clean
            folder = self.folder / "coverage"

            def write_reports(*args):
                atomic_json(folder / "coverage.json", {"totals": {"num_statements": 5, "num_branches": 2}})
                (folder / "coverage.xml").touch()
                return [{"ok": True}]

            write_reports()
            self.assertFalse(check.check(self.report, tier="full"))
            acceptance.assert_not_called()
            git.side_effect = [clean, dict(clean, revision="def")]
            integration.side_effect = write_reports
            self.assertFalse(check.check(self.report, tier="full"))
            acceptance.assert_called_once()
            self.assertIn("revision changed", json.loads(self.report.read_text("utf8"))["error"])
