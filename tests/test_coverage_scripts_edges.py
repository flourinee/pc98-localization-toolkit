# SPDX-License-Identifier: GPL-2.0-only
"""Additional CLI, fallback and handoff checks, including deployed flat entry points."""

import csv
import io
import json
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch

from helpers import ROOT, SKILLS, ExchangeFixture, cli, dump, gaps, local_model, skill, term_data, terms, tm, unified

sys.path.insert(0, str(ROOT / "scripts"))
import bundle
import run_example
import run_unittests
import validate

probe = skill("debug-pc98-dosbox-x", "run_probe")
context = skill("translate-pc98-text", "translation_context")


class EntryPoints(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        saved = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), saved))

    def test_compatibility_entry_points_are_importable(self):
        for group, name in [
            ("build-pc98-text-toolchain", "audit_ops"),
            ("build-pc98-text-toolchain", "static_interpreter"),
            ("build-pc98-text-toolchain", "export_stream_records"),
            ("build-pc98-fonts", "build_wqy_interchange"),
            ("debug-pc98-dosbox-x", "compare_binary_regions"),
            ("debug-pc98-dosbox-x", "self_test"),
            ("localize-game-text-two-pass", "audit_localization"),
            ("translate-pc98-text", "prepare_full_context"),
        ]:
            with self.subTest(group=group, name=name):
                module = skill(group, name)
                self.assertTrue(callable(module.main))
        self.assertTrue(callable(run_unittests.run))
        # A source distribution can already have the runtime on sys.path.
        orig_is_dir = Path.is_dir
        with patch.object(
            Path,
            "is_dir",
            autospec=True,
            side_effect=lambda p: False if p.name == "pc98_toolkit" else orig_is_dir(p),
        ):
            info = runpy.run_path(
                str(SKILLS / "build-pc98-fonts/assets/common/__init__.py"), run_name="common.standalone"
            )
        self.assertIn("FontMap", info["__all__"])

    def test_checker_and_example_reject_nonready_stages(self):
        report = self.tmp / "check.json"
        with (
            patch.object(validate, "validate", return_value={"ok": False}),
            patch.object(sys, "argv", ["check", "--report", str(report)]),
            self.assertRaises(SystemExit) as exit_result,
        ):
            runpy.run_path(str(ROOT / "scripts/check.py"), run_name="__main__")
        self.assertEqual(exit_result.exception.code, 1)
        self.assertFalse(json.loads(report.read_text("utf8"))["ok"])
        original_load = run_example.load_module

        def load_wrong_report(name, path):
            module = original_load(name, path)
            if name == "project_manifest":
                module.verify = lambda *a, **kw: {"ready": False}
            return module

        with (
            patch.dict(sys.modules),
            patch.object(run_example, "load_module", side_effect=load_wrong_report),
            self.assertRaisesRegex(RuntimeError, "preservation failed"),
        ):
            run_example.run(self.tmp / "example")

    def test_probe_containment_and_nonwindows_process_options(self):
        with (
            patch.object(Path, "resolve", side_effect=[self.tmp, self.tmp / "game"]),
            self.assertRaisesRegex(ValueError, "leaves"),
        ):
            probe.inside(self.tmp / "game", "hidden")
        proc = Mock(pid=1, returncode=1)
        proc.poll.return_value = 1
        fixture = self.tmp / "input"
        fixture.touch()
        plan = dict(
            out=self.tmp / "job",
            plan_path=fixture,
            emulator=fixture,
            inputs=[],
            outputs=[dict(path=Path("result"), bytes=1)],
            font=fixture,
            font_hash=probe.digest(fixture),
            mode="bmp",
            plan={},
            entry=Path("fixture.com"),
            args=[],
            cycles=123,
            font_target="font.bmp",
            timeout=1,
        )
        platform = SimpleNamespace(platform="linux")
        with patch.object(probe, "sys", platform), patch.object(probe.subprocess, "Popen", return_value=proc) as child:
            failed = probe.run(plan)
        self.assertIn("before expected", failed["error"])
        self.assertIsNone(child.call_args.kwargs["startupinfo"])

    def test_installer_probe_success_and_revision_without_git(self):
        import install

        with patch("subprocess.run", return_value=Mock(returncode=0)) as child:
            install.probe_runtime(self.tmp)
            self.assertIn("-I", child.call_args.args[0])
        self.assertIsNone(bundle.native_revision(self.tmp))

    def test_validate_oversized_input_without_allocating_100_mib(self):
        target = ROOT / "VERSION"
        stat = Path.stat

        def reported_size(path, *args, **kwargs):
            result = stat(path, *args, **kwargs)
            if path == target:
                return SimpleNamespace(st_mode=result.st_mode, st_size=100 * 1024 * 1024)
            return result

        with patch.object(validate, "source_files", return_value=[target]), patch.object(Path, "stat", reported_size):
            report = validate.validate(ROOT, check_git=False)
        self.assertIn("oversized GitHub source file: VERSION", report["problems"])
        with (
            patch.object(validate, "validate", return_value={"ok": True}),
            patch.object(sys, "argv", ["validate"]),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(validate.main(), 0)

    def test_context_batch_preexisting_fields_and_invalid_sources(self):
        script = Path(skill("localize-game-text-two-pass", "make_context_batches").__file__)
        source, target = self.tmp / "input.csv", self.tmp / "out.csv"
        args = ["--input", source, "--output", target]
        source.write_text("invalid\n")
        cli(script, *args, expected=2)
        source.write_text(
            "file,offset,original_text,batch_id,context_after,branch_context\nfile,4,line,existing,keep,preserved\n"
        )
        cli(script, *args)
        with target.open(encoding="utf-8-sig") as handle:
            row = next(csv.DictReader(handle))
        self.assertEqual(
            (row["batch_id"], row["context_after"], row["branch_context"]), ("existing", "keep", "preserved")
        )
        invalid: list[tuple[str, Any]] = [
            ("--branch-manifest", {}),
            ("--branch-manifest", [{}]),
            ("--character-bible", []),
        ]
        for opt, val in invalid:
            cli(script, *args, opt, dump(self.tmp / "bad.json", val), expected=2)


class TranslationBoundaries(ExchangeFixture):
    def test_unavailable_source_and_bound_review_evidence(self):
        with self.assertRaisesRegex(ValueError, "ledger"):
            unified.audit(self.master, self.terms)
        with patch.object(unified, "audit_rows", side_effect=unified.AuditError("invalid encoding")):
            report = unified.audit(self.master, self.terms, dump(self.root / "bad.json", {}), placeholder_regex="x")
        self.assertIn("invalid encoding", report["mechanical"]["error"])
        self.assertFalse(report["review_evidence"]["integrity_ok"])
        cli(
            unified.__file__,
            "--manifest",
            self.master,
            "--terminology",
            self.terms,
            "--report",
            self.master,
            expected=2,
        )
        snapshot = context.make_context(self.data, term_data())
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            context.validate_context(dict(snapshot, snapshot_fingerprint="other"))

    def test_nonoverlap_and_case_specific_name_forms(self):
        one = term_data()["terms"][0]
        second = dict(one, id="other", source="unrelated")
        ledger = dict(term_data(), terms=[dict(one, form="full"), second])
        result = terms.audit_terms(ledger, [dict(id="r", original_text="Alpha", effective_text="Beta")])
        self.assertEqual(result["review_candidates"][0]["kind"], "unresolved_name_form")

    def test_mixed_decisions_and_legacy_second_pass(self):
        self.export(handoff_options={"require_full_read": True, "allow_localized_adaptation": False})
        self.assertIn("review-context", (self.batch / "HANDOFF.md").read_text("utf8"))
        self.accept()
        self.accept(value="Other", index=1)
        csv_path = self.batch / "translations.csv"
        result = local_model.generate(self.batch, csv_path, self.root / "out")
        self.assertEqual(result["translated"], 0)
        record = next(tm.text_records(self.data))[1]
        record.pop("translation_second", None)
        meta, _ = gaps.load_batch(self.batch)
        rows = gaps.read_csv(csv_path, meta)
        rows[0]["_phases"] = {"translation_final": rows[0]["translation"], "translation_second": ""}
        merged, summary = gaps.merge(self.data, meta, rows, terminology=term_data())
        self.assertTrue(summary["ok"], summary)
        self.assertNotIn("translation_second", next(tm.text_records(merged))[1])


class PerformanceSmoke(unittest.TestCase):
    def test_candidate_outputs_contain_fingerprints_and_samples(self):
        path = ROOT / "scripts/profile_candidates.py"
        saved = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), saved))
        with (
            patch.object(bundle, "write_json") as writer,
            redirect_stdout(io.StringIO()),
            patch("timeit.repeat", return_value=[0.02, 0.03, 0.01]),
        ):
            runpy.run_path(str(path), run_name="__main__")
            report = writer.call_args.args[1]["results"]
        self.assertEqual(set(report), {"vm", "ne", "fat", "binary"})
        for result in report.values():
            self.assertEqual(len(result["result_sha256"]), 64)
            self.assertGreater(result["median_ms"], 0)
            self.assertTrue(result["self_percent"])
        self.assertTrue(callable(runpy.run_path(str(path))["measure"]))
