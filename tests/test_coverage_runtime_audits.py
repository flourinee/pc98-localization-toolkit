# SPDX-License-Identifier: GPL-2.0-only
"""Exercise public module entry points as well as their typed validation boundaries."""

import json
import runpy
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

from helpers import dump, review

from pc98_toolkit import audit_localization as audit
from pc98_toolkit import audit_review_ledger as ledger
from pc98_toolkit import text_structure as ts


class RuntimeCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def cli(self, module, *args, expected=0):
        """Run the same parser, error handling and exit path as python -m."""
        name = "pc98_toolkit." + module
        out, err = StringIO(), StringIO()
        with patch.object(sys, "argv", [name, *map(str, args)]), warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*found in sys.modules.*", category=RuntimeWarning)
            with redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as exit_info:
                runpy.run_module(name, run_name="__main__")
        self.assertEqual(exit_info.exception.code, expected, err.getvalue() + out.getvalue())
        return err.getvalue() if expected == 2 else out.getvalue()


class StructureTests(RuntimeCase):
    def test_bad_structure(self):
        for value in json.loads("[null,0]"):
            with self.assertRaises(ValueError):
                ts.find_spans(value)
            with self.assertRaises(ValueError):
                ts.split_text(value)
            with self.assertRaises(ValueError):
                ts.ensure_plain(value)
            with self.assertRaises(ValueError):
                ts.restore_text(ts.split_text("valid"), value)
        with self.assertRaisesRegex(ValueError, "symbols"):
            ts.find_spans("text", symbols=[""])
        kwargs: dict[str, Any]
        for kwargs in (dict(record_id=""), dict(spans={}), dict(spans=[{"unknown": 1}]),
                       dict(spans=[{"start": 0, "end": 1, "kind": ""}])):
            with self.assertRaises(ValueError):
                ts.split_text("A", **kwargs)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            ts.validate_structure({})
        for items, error in (([1], "items"), ([{}], "incomplete"), ([], "disagrees")):
            data = ts.split_text("A{name}")
            del data["structure_sha256"]
            data["items"] = items
            data["structure_sha256"] = ts.fingerprint(data)
            with self.assertRaisesRegex(ValueError, error):
                ts.validate_structure(data)

    def test_restoration_cli_input_identity_and_exact_newlines(self):
        src = dump(self.root / "src.json", {"source_text": "A{n}B"})
        dest = self.root / "map.json"
        plain, report, final = (self.root / f for f in ("plain", "log", "translated"))
        split = ["text_structure", "split", "--input", src, "--out", dest]
        self.cli(*split, "--plain-out", dest, expected=2)
        self.cli(*split)
        self.cli(*split, "--plain-out", plain)
        self.assertEqual(plain.read_bytes(), b"AB")
        restore = ["text_structure", "restore", "--structure", dest, "--reviewed-text", plain, "--out", final]
        plain.write_bytes(b" ")
        self.cli(*restore, expected=2)
        plain.write_bytes(b"X\r\nY")
        self.cli(*restore)
        self.cli(*restore, "--report", report)
        self.assertEqual(final.read_bytes(), b"X{n}\r\nY")
        self.assertEqual(json.loads(report.read_text("utf-8"))["text"], "X{n}\r\nY")


class LocalizationTests(RuntimeCase):
    def test_visible_controls_and_filters(self):
        data = {"files": [None, {"records": 0}, {"name": "p\\b", "controls": [
            None, {"kind": "text"}, {"offset": 1}, {"offset": 2, "rendered_text": "。"}]}]}
        control = dump(self.root / "controls", data)
        self.assertEqual(audit.load_visible_controls(control), {("p/b", 2): "。"})
        terms = self.root / "terms.csv"
        terms.write_text("日文,译名\n日,day\n,ignored\nfoo,\n", encoding="utf-8-sig")
        self.assertEqual(audit.load_terms(terms), [("日", "day")])
        rows: list[dict[str, Any]] = [dict(file="p/b", original_text="日{var}\n", offset=0, length=2, byte_limit="0x2",
                     translation_polished="A。。"), dict(id="empty", original_text="text")]
        result = audit.audit_rows(rows, terms=[*audit.load_terms(terms), ("absent", "ok")], controls=audit.load_visible_controls(control),
                                  max_total_bytes=4, require_two_pass=True)
        self.assertEqual(result["encoded_text_bytes"], 5)
        self.assertEqual({p["kind"] for p in result["problems"]}, {
            "literal_control_sequence_mismatch", "placeholder_mismatch", "missing_first_pass",
            "missing_polished_pass", "terminology", "duplicate_punctuation", "literal_control_punctuation_duplicate",
            "row_byte_limit", "total_byte_limit"})
        terms.write_text("bad\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "terminology"):
            audit.load_terms(terms)

    def test_translation_module_cli(self):
        src, report = self.root / "rows.csv", self.root / "nested" / "audit.json"
        src.write_text("file,offset,length,original_text,translation_polished\ns,1,3,old,new\n", encoding="utf-8")
        args = ["audit_localization", "--csv", src]
        self.assertTrue(json.loads(self.cli(*args))["ok"])
        self.assertIn("translation_first", self.cli(*args, "--require-two-pass", expected=2))
        result = self.cli(*args, "--max-total-bytes", 1, "--report", report, expected=1)
        self.assertEqual(json.loads(result), json.loads(report.read_text("utf-8")))


class LedgerTests(RuntimeCase):
    def test_malformed_and_noneditable(self):
        row = dict(id="r", original_text="a", translation_final="b")
        rec = review(row)
        broken = ledger.validate_review(dict(rec, source_sha256="no", accuracy="maybe", coverage=None,
                                             first_pass_reviewed=1, pending_actions=[None]))
        self.assertEqual(set(broken), {"invalid_source_sha256", "invalid_accuracy", "invalid_coverage",
                                       "invalid_first_pass_reviewed", "invalid_pending_actions"})
        rows = [dict(row, id=""), {"id": "x"}, dict(row, scope="typo"),
                dict(row, scope="structural", scope_reason="fixed"),
                dict(row, id="r2", translation_final="")]
        result = ledger.audit(rows, [rec, {}, review(rows[-1])])
        self.assertEqual(result["status_counts"], {"excluded": 1, "missing_translation": 1})
        self.assertEqual({i["kind"] for i in result["problems"]},
                         {"missing_id", "invalid_text_fields", "invalid_scope", "missing_review_id"})

    def test_ledger_module_cli(self):
        src, target, records = (self.root / i for i in ("corpus.csv", "report.json", "review.jsonl"))
        header = "id,original_text,translation_final\n"
        args = ["audit_review_ledger", "--csv", src, "--ledger", records]
        records.write_text("\n{}\n", encoding="utf-8")
        self.assertEqual(ledger.load_ledger(records), [{}])
        with self.assertRaises(ValueError):
            ledger.load_ledger(target, b'{"reviews":1}')
        for data, msg in (("a,a\n", "duplicate"), ("a,b\n", "missing CSV"),
                          (header + "r,a\n", "width"), (header + "r,a,b,c\n", "width")):
            src.write_text(data, encoding="utf-8")
            self.assertIn(msg, self.cli(*args, expected=2))
        src.write_text(header + "r,a,b\n", encoding="utf-8")
        self.assertIn("overwrite", self.cli(*args, "--report", records, expected=2))
        self.assertFalse(json.loads(self.cli(*args, expected=1))["integrity_ok"])
        records.write_text("", encoding="utf-8")
        self.assertFalse(json.loads(self.cli(*args))["coverage_complete"])
        self.cli(*args, "--require-complete", expected=1)
        dump(records, review(dict(id="r", original_text="a", translation_final="b")))
        self.cli(*args, "--require-two-pass", "--report", target)
        self.assertEqual(json.loads(target.read_text("utf-8"))["ready_rows"], 1)
