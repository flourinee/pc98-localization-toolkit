"""Regression cases for stale review and false completion claims."""

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from helpers import skill

tool = skill("localize-game-text-two-pass", "audit_review_ledger")


def row(row_id="dialogue:1", **updates):
    result = {"id": row_id, "original_text": "おはよう。\x1f%01", "translation_final": "早上好。\x1f%01"}
    result.update(updates)
    return result


def review(current, **updates):
    result = {
        "id": current["id"],
        "source_sha256": tool.text_hash(current["original_text"]),
        "translation_sha256": tool.text_hash(current["translation_final"]),
        "coverage": "full",
        "first_pass_reviewed": True,
        "second_pass_reviewed": True,
        "accuracy": "pass",
        "terminology": "pass",
        "voice": "pass",
        "context_refs": ["scene:1/consumer:2"],
        "pending_actions": [],
    }
    result.update(updates)
    return result


class ReviewLedgerTests(unittest.TestCase):
    def test_single_translation_proofreading_does_not_require_a_second_translation(self):
        current = row()
        record = review(current, second_pass_reviewed=False)
        self.assertTrue(tool.audit([current], [record])["coverage_complete"])
        self.assertFalse(tool.audit([current], [record], require_two_pass=True)["coverage_complete"])
        del record["first_pass_reviewed"]
        del record["second_pass_reviewed"]
        self.assertTrue(tool.audit([current], [record])["coverage_complete"])
        record["pending_actions"] = ["Resolve unnatural Chinese before accepting this row"]
        self.assertFalse(tool.audit([current], [record])["coverage_complete"])

    def test_current_two_pass_review_and_reasoned_exclusion(self):
        current = row()
        structural = row(
            "condition:1",
            original_text="F1=3",
            translation_final="",
            scope="structural",
            scope_reason="event expression",
        )
        result = tool.audit([current, structural], [review(current)])
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(result["editable_rows"], 1)
        self.assertEqual(result["ready_rows"], 1)

    def test_populated_translation_is_not_a_review(self):
        result = tool.audit([row()], [])
        self.assertTrue(result["integrity_ok"])
        self.assertFalse(result["coverage_complete"])
        self.assertEqual(result["ready_rows"], 0)

    def test_limited_review_is_consistent_but_incomplete(self):
        current = row()
        record = review(current, coverage="limited", first_pass_reviewed=False, second_pass_reviewed=False)
        result = tool.audit([current], [record])
        self.assertTrue(result["integrity_ok"])
        self.assertEqual(result["current_full_review_rows"], 0)
        self.assertFalse(result["coverage_complete"])

    def test_full_read_with_findings_or_pending_actions_is_not_ready(self):
        current = row()
        update: dict[str, Any]
        for update in (
            {"accuracy": "needs_work"},
            {"terminology": "pending"},
            {"pending_actions": ["confirm speaker"]},
        ):
            with self.subTest(update=update):
                result = tool.audit([current], [review(current, **update)])
                self.assertTrue(result["integrity_ok"])
                self.assertEqual(result["current_full_review_rows"], 1)
                self.assertEqual(result["ready_rows"], 0)

    def test_exact_fingerprints_detect_changed_translation_source_and_controls(self):
        original = row()
        update: dict[str, Any]
        for update in (
            {"translation_final": "你好。\x1f%01"},
            {"original_text": "こんばんは。\x1f%01"},
            {"translation_final": "早上好。␟%01"},
            {"translation_final": original["translation_final"] + " "},
        ):
            with self.subTest(update=update):
                result = tool.audit([row(**update)], [review(original)])
                self.assertFalse(result["integrity_ok"])
                self.assertEqual(result["current_full_review_rows"], 0)

    def test_duplicate_and_unknown_ids_rejected(self):
        current = row()
        for rows, records in (
            ([current, current], [review(current)]),
            ([current], [review(current), review(current)]),
            ([current], [review(row("unknown"))]),
        ):
            with self.subTest(rows=rows, records=records):
                self.assertFalse(tool.audit(rows, records)["integrity_ok"])

    def test_unproved_full_coverage_and_not_applicable_rejected(self):
        current = row()
        update: dict[str, Any]
        for update in (
            {"context_refs": []},
            {"first_pass_reviewed": "true"},
            {"voice": "not_applicable"},
            {"accuracy": "not_applicable"},
        ):
            with self.subTest(update=update):
                self.assertFalse(tool.audit([current], [review(current, **update)])["integrity_ok"])
        self.assertTrue(
            tool.audit([current], [review(current, voice="not_applicable", voice_note="System label")])[
                "coverage_complete"
            ]
        )

    def test_false_empty_or_unexplained_exclusion_rejected(self):
        self.assertFalse(tool.audit([row(scope="out_of_scope")], [])["integrity_ok"])
        self.assertFalse(tool.audit([row(scope="empty", scope_reason="empty")], [])["integrity_ok"])

    def test_empty_corpus_does_not_report_success(self):
        result = tool.audit([], [])
        self.assertFalse(result["integrity_ok"])
        self.assertFalse(result["coverage_complete"])

    def test_malformed_status_values_are_integrity_errors(self):
        current = row()
        update: dict[str, Any]
        for update in ({"coverage": []}, {"accuracy": {}}, {"pending_actions": "none"}):
            with self.subTest(update=update):
                self.assertFalse(tool.audit([current], [review(current, **update)])["integrity_ok"])

    def test_cli_report_does_not_change_inputs_or_export_text(self):
        with tempfile.TemporaryDirectory(prefix="review 中文 ") as temporary:
            base = Path(temporary)
            current = row(original_text="おはよう。\r\n%01", translation_final="早上好。\r\n%01")
            csv_path, ledger_path, report_path = base / "current.csv", base / "ledger.jsonl", base / "report.json"
            with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(current))
                writer.writeheader()
                writer.writerow(current)
            ledger_path.write_text(json.dumps(review(current), ensure_ascii=False) + "\n", encoding="utf-8")
            before = (csv_path.read_bytes(), ledger_path.read_bytes())
            cmd = [
                sys.executable,
                "-X",
                "utf8",
                str(Path(tool.__file__)),
                "--csv",
                str(csv_path),
                "--ledger",
                str(ledger_path),
            ]
            run = subprocess.run(cmd + ["--report", str(report_path), "--require-complete"], capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr.decode("utf-8"))
            self.assertEqual(before, (csv_path.read_bytes(), ledger_path.read_bytes()))
            report = report_path.read_text(encoding="utf-8")
            self.assertNotIn("早上好", report)
            self.assertNotIn("おはよう", report)
            rejected = subprocess.run(cmd + ["--report", str(csv_path)], capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertEqual(before[0], csv_path.read_bytes())

    def test_require_complete_does_not_turn_pending_into_an_integrity_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            csv_path, ledger_path = base / "current.csv", base / "ledger.json"
            current = row()
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(current))
                writer.writeheader()
                writer.writerow(current)
            ledger_path.write_text("[]", encoding="utf-8")
            cmd = [
                sys.executable,
                "-X",
                "utf8",
                str(Path(tool.__file__)),
                "--csv",
                str(csv_path),
                "--ledger",
                str(ledger_path),
            ]
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(subprocess.run(cmd + ["--require-complete"], capture_output=True).returncode, 1)


if __name__ == "__main__":
    unittest.main()
