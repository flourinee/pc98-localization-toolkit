# SPDX-License-Identifier: GPL-2.0-only
"""Check selection, result accounting and the public verification commands."""
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import fast_suite

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check


def case_ids(suite):
    for child in suite:
        if isinstance(child, unittest.TestSuite):
            yield from case_ids(child)
        else:
            yield child.id()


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
        with patch.object(loader, "loadTestsFromName", return_value=unittest.TestSuite()), \
                self.assertRaisesRegex(ValueError, "Empty fast suite"):
            fast_suite.load_tests(loader, unittest.TestSuite(), None)

    def test_fast_only_runs_the_selected_suite_and_propagates_failure(self):
        with patch.object(check, "validate") as validate, \
                patch.object(check, "run_command", return_value={"ok": False}) as run:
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
            with patch.object(sys, "argv", argv + flag), redirect_stderr(StringIO()), \
                    self.assertRaises(SystemExit) as error:
                check.main()
            self.assertEqual(error.exception.code, 2)
        with patch.object(sys, "argv", argv), patch.object(check, "check", return_value=True) as run:
            self.assertEqual(check.main(), 0)
            self.assertEqual(run.call_args.args[0], ROOT / ".artifacts/checks/fast/report.json")
