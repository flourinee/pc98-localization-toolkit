# SPDX-License-Identifier: GPL-2.0-only
"""An exit code alone is insufficient evidence that a test suite executed."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check


class CheckRunnerTests(unittest.TestCase):
    def test_execution_counts_gate_empty_failed_skipped_and_valid_suites(self):
        cases = {
            "empty": ("", 0, False),
            "pass": ("def test_case(self): self.assertEqual(2 + 2, 4)", 1, True),
            "failure": ('def test_case(self): self.fail("expected")', 1, False),
            "error": ('def test_case(self): raise ValueError("expected")', 1, False),
            "skip": ('def test_case(self): self.skipTest("expected")', 1, False),
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, (body, count, wanted) in cases.items():
                with self.subTest(name=name), contextlib.redirect_stdout(io.StringIO()):
                    folder = root / name
                    folder.mkdir()
                    (folder / "test_fixture.py").write_text(
                        "import unittest\nclass Example(unittest.TestCase):\n    " + (body or "pass") + "\n",
                        encoding="utf-8",
                    )
                    stats = folder / "result.json"
                    command = [
                        sys.executable,
                        "-X",
                        "utf8",
                        "-B",
                        str(ROOT / "scripts/run_unittests.py"),
                        "--start",
                        str(folder),
                        "--pattern",
                        "test_*.py",
                        "--report",
                        str(stats),
                    ]
                    result = check.run_command(name, command, folder, unittest_report=stats)
                    self.assertEqual(result["ok"], wanted)
                    self.assertEqual(result["counts"]["tests"], count)

    def test_missing_or_stale_result_fails_and_self_checks_need_no_test_count(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(temporary)
            stats = folder / "result.json"
            stats.write_text('{"ok": true}', encoding="utf-8")
            command = [sys.executable, "-c", 'print("selfcheck")']
            self.assertFalse(check.run_command("missing", command, folder, unittest_report=stats)["ok"])
            self.assertTrue(check.run_command("selfcheck", command, folder)["ok"])


if __name__ == "__main__":
    unittest.main()
