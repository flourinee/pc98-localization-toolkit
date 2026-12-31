# SPDX-License-Identifier: GPL-2.0-only
import json
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from helpers import ROOT, SKILLS, cli_run, skill, tool

from pc98_toolkit import report_logs as logs
from pc98_toolkit.errors import AdapterError
from pc98_toolkit.io import atomic_json, read_json

report_view = tool(SKILLS / "pc98-runtime", "report_view")


class ReportViews(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.a = self.root / "a"
        self.b = self.root / "b"
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(StringIO()))

    def test_summary_size_filters_and_occurrences(self):
        bad = {"kind": "width", "id": "x", "value": "不返回正文"}
        result = {
            "format": "test",
            "ok": False,
            "cases": 10000,
            "files": ["x", {"file": "A", "problems": [bad] * 10000}],
            "routes": [
                {
                    "layout": {"problems": [{"record_id": "y", "page": 3, "problem": "overflow"}]},
                    "events": [{"record_id": "n", "kind": "text", "text": "长句"}],
                }
            ],
            "inputs": [{"file": "A", "sha256": "abc"}],
            "records": [{"id": 1, "before": 1, "after": 2}],
            "row_status": [{"id": "x", "status": "missing_review"}, {"id": "z", "status": "ready"}],
            "full_read_required": True,
            "full_read_evidence": {"missing": ["q"], "invalid": []},
            "independent_review_required": True,
            "independent_review_missing": ["k"],
            "stale_stages": {"pack": "input changed"},
            "mechanical": {"error": "unreadable"},
            "op_static": {"ok": False, "status": "unverified"},
        }
        summary = logs.write_logs(result, self.a)
        self.assertEqual(summary["counts"], {"events": 1, "issues": 10007, "review": 1, "evidence": 1, "changes": 1})
        self.assertEqual(len(summary["first_issues"]), 5)
        self.assertEqual(summary, logs.view(self.a))
        self.assertNotIn("不返回正文", str(summary))
        self.assertLess(len(json.dumps(summary, ensure_ascii=False)), 2000)
        self.assertEqual(logs.view(self.a, "full"), result)
        self.assertEqual(logs.view(self.a, "issues", filters={"file": "A", "id": "x"})["total"], 10000)
        self.assertEqual(logs.view(self.a, "detail", filters={"page": "3", "section": "layout"})["total"], 1)
        self.assertEqual(logs.view(self.a, "detail", channel="events", filters={"route": "0"})["items"][0]["id"], "n")
        for name in logs.CHANNELS:
            self.assertTrue((self.a / f"{name}.jsonl").is_file())
        with self.assertRaises(AdapterError):
            logs.write_logs({}, self.a)

    def test_pagination_diff_and_integrity(self):
        old = {"ok": False, "problems": [{"id": "x"}, {"id": "x"}, {"id": "y"}]}
        logs.write_logs(old, self.a)
        logs.write_logs({"ok": False, "problems": [{"id": "x"}, {"id": "z"}]}, self.b)
        first = logs.view(self.a, "issues", limit=1)
        last = logs.view(self.a, "issues", cursor=first["next"])
        self.assertEqual([x["id"] for x in first["items"] + last["items"]], ["x", "x", "y"])
        self.assertIsNone(last["next"])
        for folder, filters in [(self.a, {"id": "x"}), (self.b, {})]:
            with self.assertRaises(AdapterError):
                logs.view(folder, "issues", cursor=first["next"], filters=filters)
        with self.assertRaises(ValueError):
            logs.view(self.a, "diff")
        changes = logs.view(self.b, "diff", previous=self.a)
        self.assertEqual(
            [(c["change"], c["item"]["id"]) for c in changes["items"]],
            [("added", "z"), ("removed", "x"), ("removed", "y")],
        )
        (self.a / "issues.jsonl").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "log changed"):
            logs.view(self.a, "issues")
        (self.b / "issues.jsonl").unlink()
        self.assertEqual(logs.view(self.b, "detail", channel="events")["total"], 0)

    def test_cli(self):
        data = {"ok": False, "problems": [{"id": "z" * 1000, "kind": "\0" * 400, "file": "\0" * 400, "page": 0}] * 9}
        f = self.root / "report.json"
        atomic_json(f, data)
        args = ["--log-dir", str(self.a)]
        self.assertEqual(report_view.main(args + ["--capture", str(f)]), 0)
        self.assertLess(len(self.output.getvalue()), 2000)
        with self.assertRaises(ValueError):
            logs.view(self.a, "full")
        self.assertEqual(logs.view(self.a, "full", report=f), data)
        with self.assertRaises(SystemExit):
            report_view.main(args + ["--view", "issues", "--limit", "0"])
        atomic_json(f, {"ok": True})
        with self.assertRaisesRegex(ValueError, "different"):
            logs.view(self.a, "full", report=f)
        logs.emit(data, Namespace(log_dir=None), f)
        with self.assertRaises(ValueError):
            logs.emit(data, Namespace(log_dir=None))
        actual = cli_run(
            SKILLS / "pc98-runtime/report_view.py", *args, "--view", "detail", "--channel", "issues", "--limit", "3"
        )
        self.assertEqual(len(json.loads(actual.stdout)["items"]), 3)

    def test_verification(self):
        path = SKILLS / "build-pc98-release/scripts/project_manifest.py"
        project = self.root / "manifest"
        cli_run(path, "init", "--name", "sample", "--manifest", project)
        reply = cli_run(path, "verify", "--manifest", project, "--log-dir", self.a, "--require-complete", expected=1)
        self.assertFalse(json.loads(reply.stdout)["ready"])
        self.assertFalse(logs.view(self.a, "full")["ready"])
        reply = cli_run(path, "verify", "--manifest", project, "--summary", "--report", self.root / "saved")
        self.assertTrue(json.loads(reply.stdout)["ok"])

    def test_integrated(self):
        p = self.root
        example = ROOT / "examples/static-interpreter"
        engine = SKILLS / "build-pc98-text-toolchain/scripts/static_interpreter.py"
        log = p / "run"
        r = cli_run(
            engine,
            "run",
            "--spec",
            example / "op-spec.json",
            "--input",
            example / "SCENE.BIN",
            "--output",
            p / "trace.json",
            "--log-dir",
            log,
            "--text-mode",
            "address",
            "--state",
            example / "true-state.json",
        )
        self.assertEqual(json.loads(r.stdout), logs.view(log))
        self.assertNotIn("YES", (log / "events.jsonl").read_text(encoding="utf-8"))
        production = skill("build-pc98-release", "production")
        atomic_json(p / "plan", {"trace": "trace.json", "profile": "window"})
        with self.assertRaisesRegex(ValueError, "original"):
            production.process("screen", p / "plan", p / "screen")
        atomic_json(p / "plan", {"window": {"width": 32, "height": 16}, "text": "字"})
        self.assertEqual(
            production.main(
                ["wrap", "--plan", str(p / "plan"), "--out", str(p / "wrapped"), "--log-dir", str(p / "task")]
            ),
            0,
        )
        self.assertEqual(logs.view(p / "task", "full", report=p / "wrapped"), {"text": "字"})
        cli_run(ROOT / "scripts/run_example.py", "--out", p / "sample")
        sample = p / "sample"
        ex = ROOT / "examples/minimal-project"
        cmd = [
            engine.with_name("audit_ops.py"),
            "--manifest",
            sample / "text-manifest.json",
            "--source-root",
            ex / "original",
            "--rebuilt-root",
            sample,
            "--profile",
            sample / "op-profile.json",
            "--report",
            sample / "op-audit.json",
        ]
        s = cli_run(*cmd, "--log-dir", self.a)
        self.assertTrue(json.loads(s.stdout)["ok"])
        cli_run(*cmd, "--log-dir", self.a, expected=2)
        cli_run(*cmd, "--log-dir", sample / "op-audit.json" / "nested", expected=2)
        s = cli_run(
            SKILLS / "translate-pc98-text/scripts/audit_translation.py",
            "--manifest",
            sample / "text-manifest.json",
            "--terminology",
            ex / "terminology.json",
            "--ledger",
            sample / "reviews.json",
            "--encoding",
            "utf-8",
            "--op-report",
            sample / "op-audit.json",
            "--report",
            sample / "translation-audit.json",
            "--summary",
        )
        self.assertEqual(json.loads(s.stdout)["ok"], read_json(sample / "translation-audit.json")["ok"])
