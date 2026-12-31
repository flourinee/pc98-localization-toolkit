# SPDX-License-Identifier: GPL-2.0-only
"""A successful parser run cannot establish that someone reviewed or played the game."""

import tempfile
import unittest
from contextlib import chdir
from pathlib import Path

from helpers import dump, fixture, make_op_report, projects, review, term_data

from pc98_toolkit.gap_scan import scan
from pc98_toolkit.io import sha256_file


class StageEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "project.json"
        self.master = fixture(self.root)
        self.line = self.master["files"][0]["records"][1]
        self.line.update(translation_draft="Beta", translation_final="Beta")
        self.stream = self.root / "op-rebuilt/F0.BIN"
        self.op = make_op_report(self.root, self.master)

    def project(self, graph, **options):
        data = projects.create("story", dependencies=graph, **options)
        projects.add_artifact(data, self.path, "text_manifest", self.root / "op-master.json")
        projects.add_artifact(data, self.path, "pack", self.stream, ["text_manifest"])
        projects.add_artifact(data, self.path, "op_static_report", self.op, ["text_manifest", "pack"])
        return data

    def test_same_op_evidence_under_both_policies_and_on_reopen(self):
        graph = {"pack": [], "playtest": ["pack"]}
        strict = self.project(graph)
        projects.set_stage(strict, self.path, "pack", "complete", ["op_static_report"])
        with self.assertRaisesRegex(ValueError, "playtest_report"):
            projects.set_stage(strict, self.path, "playtest", "complete", ["op_static_report"])
        self.assertEqual(strict["stages"]["playtest"]["status"], "pending")
        trusted = self.project(graph, evidence_policy="trust-ai")
        for name in graph:
            projects.set_stage(trusted, self.path, name, "complete", ["op_static_report"])
        result = projects.verify(trusted, self.path)
        self.assertTrue(result["ready"])
        self.assertIn("playtest", result["stage_checks_skipped"])
        persisted = projects.load(dump(self.path, trusted))
        persisted["project"]["evidence_policy"] = "strict"
        self.assertIn("playtest", projects.verify(persisted, self.path)["stale_stages"])
        self.stream.write_bytes(b"wrong build")
        self.assertFalse(projects.verify(trusted, self.path)["ready"])

    def test_playtest_must_run_every_planned_route_on_the_current_build(self):
        data = self.project({"playtest": []})
        cases = {"start": "menu", "load": "chapter 2"}
        plan = dump(self.root / "routes.json", cases)
        projects.add_artifact(data, self.path, "playtest_plan", plan)
        report = {
            "format": "pc98-stage-checks-v1",
            "stage": "playtest",
            "ok": True,
            "observed": cases,
            "executed": True,
            "environment": "fixture",
            "exit_code": 0,
            "inputs": {"pack": sha256_file(self.stream), "playtest_plan": sha256_file(plan)},
        }

        def accept(actual):
            log = dump(self.root / "play.json", actual)
            projects.add_artifact(data, self.path, "playtest_report", log, ["pack", "playtest_plan"])
            projects.set_stage(data, self.path, "playtest", "complete", ["playtest_report"])

        failures: list[dict[str, object]] = [
            {"observed": {"start": "menu"}},
            {"inputs": {}},
            {"executed": False},
            {"exit_code": 1},
        ]
        for changes in failures:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "playtest"):
                accept({**report, **changes})
        accept(report)
        self.assertTrue(projects.verify(data, self.path)["ready"])

    def test_changed_text_invalidates_ledger_and_gap_report_even_after_reregistration(self):
        data = self.project({"review": [], "translation_gaps": []})
        terms = dump(self.root / "terms.json", term_data())
        log = dump(self.root / "ledger.json", [review(self.line)])
        gaps = dump(self.root / "gaps.json", scan(self.master))
        for role, path in [("review_ledger", log), ("terminology", terms), ("translation_gaps", gaps)]:
            projects.add_artifact(data, self.path, role, path)
        review_roles = ["text_manifest", "review_ledger", "terminology"]
        gap_roles = ["text_manifest", "translation_gaps"]
        projects.set_stage(data, self.path, "review", "complete", review_roles)
        projects.set_stage(data, self.path, "translation_gaps", "complete", gap_roles)
        self.line["translation_final"] = "Gamma"
        projects.add_artifact(data, self.path, "text_manifest", dump(self.root / "edited.json", self.master))
        for stage, roles in [("review", review_roles), ("translation_gaps", gap_roles)]:
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, stage):
                projects.set_stage(data, self.path, stage, "complete", roles)
        current = review(self.line)
        current["review_agent"] = current["translation_agent"]
        projects.add_artifact(data, self.path, "review_ledger", dump(log, [current]))
        with self.assertRaisesRegex(ValueError, "另一位"):
            projects.set_stage(data, self.path, "review", "complete", review_roles)
        data["project"]["translation_options"] = {"require_independent_review": False}
        with self.assertRaisesRegex(ValueError, "术语"):
            projects.set_stage(data, self.path, "review", "complete", review_roles)
        glossary = term_data()
        glossary["terms"][0]["approved_translation"] = "Gamma"
        projects.add_artifact(data, self.path, "terminology", dump(terms, glossary))
        projects.set_stage(data, self.path, "review", "complete", review_roles)

    def test_a_different_pack_cannot_be_tested_using_an_unrelated_stream_report(self):
        data = self.project({"playtest": []})
        projects.add_artifact(data, self.path, "rebuilt_stream", self.stream)
        other = self.root / "other.bin"
        other.write_bytes(b"old untested package")
        projects.add_artifact(data, self.path, "pack", other)
        # Register a current OP report for the standalone stream, not for the other package.
        projects.add_artifact(data, self.path, "op_static_report", self.op, ["text_manifest", "rebuilt_stream"])
        self.assertTrue(projects.op_gate(data, self.path)["ok"])
        plan = dump(self.root / "plan.json", {"intro": "menu"})
        projects.add_artifact(data, self.path, "playtest_plan", plan)
        log = dump(
            self.root / "test.json",
            {
                "format": "pc98-stage-checks-v1",
                "stage": "playtest",
                "ok": True,
                "inputs": {"pack": sha256_file(other), "playtest_plan": sha256_file(plan)},
                "observed": {"intro": "menu"},
                "executed": True,
                "environment": "fixture",
                "exit_code": 0,
            },
        )
        projects.add_artifact(data, self.path, "playtest_report", log, ["pack", "playtest_plan"])
        with self.assertRaisesRegex(ValueError, "重建脚本"):
            projects.set_stage(data, self.path, "playtest", "complete", ["playtest_report"])

    def test_scan_uses_layer_bytes_and_order_instead_of_working_directory(self):
        from pc98_toolkit.io import digest

        layer = dump(
            self.root / "names.json",
            [
                {
                    "id": "f0:text",
                    "source_sha256": digest(b"Alpha"),
                    "expected_translation_sha256": digest(b"Beta"),
                    "translation_final": "Gamma",
                }
            ],
        )
        with chdir(self.root):
            report = scan(self.master, [Path("names.json")])
        self.assertEqual(report, scan(self.master, [layer]))
        layer.write_bytes(layer.read_bytes() + b" ")
        self.assertNotEqual(report, scan(self.master, [layer]))

    def test_extraction_compares_inventory_and_roundtrip_not_just_ok_flag(self):
        data = self.project({"extract": []})
        original = self.root / "F0.BIN"
        projects.add_artifact(data, self.path, "baseline", original)
        inventory = {"format": "pc98-source-inventory-v1", "streams": {"F0.BIN": "baseline"}}
        sources = {
            "engine_spec": Path(__file__).with_name("op_test_fixture.py"),
            "source_text_manifest": self.root / "op-master.json",
            "source_inventory": dump(self.root / "inventory.json", inventory),
        }
        for role, path in sources.items():
            projects.add_artifact(data, self.path, role, path, ["baseline"])
        coverage = {
            "format": "pc98-extraction-coverage-v1",
            "ok": True,
            "unresolved": [],
            "inputs": {r: sha256_file(p) for r, p in sources.items()},
            "roundtrip_sha256": {"F0.BIN": sha256_file(original)},
        }
        changes: list[dict[str, object]] = [{"unresolved": ["title screen"]}, {"roundtrip_sha256": {}}, {}]
        for change in changes:
            report = dump(self.root / "coverage.json", {**coverage, **change})
            projects.add_artifact(data, self.path, "extraction_coverage", report, list(sources))
            evidence = ["source_inventory", "source_text_manifest", "extraction_coverage"]
            if change:
                with self.assertRaisesRegex(ValueError, "extract"):
                    projects.set_stage(data, self.path, "extract", "complete", evidence)
            else:
                projects.set_stage(data, self.path, "extract", "complete", evidence)
        self.assertTrue(projects.verify(data, self.path)["ready"])
