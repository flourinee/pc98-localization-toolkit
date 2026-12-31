# SPDX-License-Identifier: GPL-2.0-only
"""Execution trusts selected contracts without inventing approval or method work."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

import helpers as suite
from helpers import SKILLS, cli, dump, options


class ContractExecutionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="pc98-contract-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def config(self, values):
        return dump(
            self.root / "config.json",
            {"format": options.CONFIG_FORMAT, "skill": "translate-pc98-text", "options": values, "context": {}},
        )

    def test_quality_csv_does_not_require_an_unused_draft_column(self):
        path = self.root / "final-only.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=["file", "offset", "length", "original_text", "translation_polished"]
            )
            writer.writeheader()
            writer.writerow(
                dict(file="source.bin", offset="0", length="5", original_text="Alpha", translation_polished="Beta")
            )
        tool = SKILLS / "localize-game-text-two-pass/scripts/audit_localization.py"
        self.assertTrue(json.loads(cli(tool, "--csv", path, "--encoding", "ascii").stdout)["ok"])
        failed = cli(tool, "--csv", path, "--encoding", "ascii", "--require-two-pass", expected=2)
        self.assertIn("translation_first", failed.stderr)

    def test_placeholder_regex_compares_full_matches_with_capture_groups(self):
        path = self.root / "format.csv"
        path.write_text("file,offset,length,original_text,translation_polished\nscene,0,3,%1s,%1d\n")
        tool = SKILLS / "localize-game-text-two-pass/scripts/audit_localization.py"
        result = cli(tool, "--csv", path, "--placeholder-regex", "%([0-9]+)[sd]", expected=1)
        self.assertEqual(json.loads(result.stdout)["problems"][0]["kind"], "placeholder_mismatch")

    def test_shared_handoff_preserves_selected_options(self):
        config = self.config({"translation_subagents": False, "require_two_pass": True})
        runtime = SKILLS / "pc98-runtime/pc98_options.py"
        result = cli(runtime, "inherit", "--config", config, "--shared", "localize-game-text-two-pass")
        handed = json.loads(result.stdout)
        self.assertNotIn("decision", handed)
        self.assertTrue(handed["options"]["require_two_pass"])
        self.assertFalse(handed["options"]["translation_subagents"])

    def test_current_quality_review_does_not_imply_method_work(self):
        data = suite.fixture(self.root)
        row = data["files"][0]["records"][1]
        row.update(translation_draft="", translation_final="Beta")
        master = dump(self.root / "master.json", data)
        terms = dump(self.root / "terms.json", suite.term_data())
        review = suite.review(row)
        review["review_agent"] = review["translation_agent"]
        del review["first_pass_reviewed"], review["second_pass_reviewed"]
        ledger = dump(self.root / "ledger.json", [review])
        op_report = suite.make_op_report(self.root, data)
        kwargs = dict(op_report=op_report)
        self.assertFalse(suite.unified.audit(master, terms, ledger, **kwargs)["ok"])
        result = suite.unified.audit(master, terms, ledger, **kwargs, require_independent_review=False)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["review_complete"])
        self.assertFalse(result["independent_review_complete"])
        self.assertFalse(result["full_read_evidence"]["ok"])
        for method in options.REVIEW_REQUIREMENTS:
            with self.subTest(method=method):
                flags = {"require_independent_review": False, method: True}
                self.assertFalse(suite.unified.audit(master, terms, ledger, **kwargs, **flags)["ok"])
        config = self.config({"op_report": str(op_report), "require_independent_review": False})
        output = self.root / "audit.json"
        cli(
            SKILLS / "translate-pc98-text/scripts/audit_translation.py",
            "--manifest",
            master,
            "--terminology",
            terms,
            "--ledger",
            ledger,
            "--report",
            output,
            "--config",
            config,
        )
        self.assertTrue(options.read_json(output)["review_complete"])
        self.assertEqual(options.read_json(ledger), [review])
        review["translation_sha256"] = "0" * 64
        dump(ledger, [review])
        self.assertFalse(
            suite.unified.audit(master, terms, ledger, **kwargs, require_independent_review=False)["review_complete"]
        )

    def test_required_methods_conflict_with_skipped_review(self):
        for method in options.REVIEW_REQUIREMENTS:
            with self.subTest(method=method), self.assertRaisesRegex(ValueError, "conflicts"):
                options.resolve(self.config({"skip_second_pass_and_review": True, method: True}))
            with self.subTest(api=method), self.assertRaisesRegex(ValueError, "conflicts"):
                suite.unified.audit(None, None, skip_second_pass_and_review=True, **{method: True})

    def test_new_configured_workflow_only_requires_selected_method(self):
        automatic = suite.projects.create("automatic", run_options={})
        self.assertNotIn("polish", automatic["stages"])
        self.assertEqual(automatic["stages"]["review"]["depends_on"], ["translate"])
        selected = suite.projects.create("two passes", run_options={"require_two_pass": True})
        self.assertEqual(selected["stages"]["review"]["depends_on"], ["polish"])
        self.assertTrue(selected["project"]["translation_options"]["require_two_pass"])

    def test_pack_completion_requires_current_static_evidence(self):
        data = suite.projects.create("package", dependencies={"pack": [], "release": ["pack"]})
        path = self.root / "project.json"
        master = suite.fixture(self.root)
        master_path = dump(self.root / "master.json", master)
        suite.projects.add_artifact(data, path, "text_manifest", master_path)
        with self.assertRaisesRegex(ValueError, "OP static"):
            suite.projects.set_stage(data, path, "pack", "complete", ["text_manifest"])
        self.assertEqual(data["stages"]["pack"]["status"], "pending")
        report = suite.make_op_report(self.root, master)
        stream = self.root / "op-rebuilt/F0.BIN"
        suite.projects.add_artifact(data, path, "rebuilt_stream", stream, ["text_manifest"])
        suite.projects.add_artifact(data, path, "op_static_report", report, ["text_manifest", "rebuilt_stream"])
        suite.projects.set_stage(data, path, "pack", "complete", ["op_static_report"])
        stream.write_bytes(stream.read_bytes() + b"changed")
        self.assertIn("pack", suite.projects.verify(data, path)["stale_stages"])


if __name__ == "__main__":
    unittest.main()
