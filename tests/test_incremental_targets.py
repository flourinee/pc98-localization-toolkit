# SPDX-License-Identifier: GPL-2.0-only
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_relocation import DATA, SPEC, digest

from pc98_toolkit import relocation, targets
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.io import atomic_json, read_json, sha256_file


class TargetImpact(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.plan = self.root / "plan.json"
        self.previous = self.root / "old"
        self.edits = self.root / "edit.json"
        self.dep = self.root / "speakers.json"
        atomic_json(self.dep, {"speaker": "A"})
        self.spec = dict(
            stream="s", source=str(SPEC.with_name("SCENE.BIN")), spec=str(SPEC), sha256=digest(DATA), capacity=32
        )
        self.entries = {"DOS": dict(self.spec, dependencies={"speaker": self.dep.name}), "WIN": dict(self.spec)}
        self.write_plan()
        atomic_json(self.edits, {"s:message:0": "LONG"})
        targets.build_targets(self.plan, self.previous)

    def write_plan(self):
        atomic_json(self.plan, dict(translations=self.edits.name, targets=self.entries))

    def baseline_compare(self, expected_rebuilds):
        full = self.root / "full"
        inc = self.root / "inc"
        a = targets.build_targets(self.plan, full)
        with patch.object(targets, "relocate_by_id", wraps=relocation.relocate_by_id) as rebuild:
            b = targets.build_targets(self.plan, inc, baseline=self.previous)
            self.assertEqual(rebuild.call_count, expected_rebuilds)
        self.assertEqual(a, b)

        def payload(out):
            return {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}

        self.assertEqual(payload(full), payload(inc))

    def test_verified_reuse_and_read_only_report(self):
        target = self.root / "impact.json"
        preview = targets.preview_impact(self.plan, self.previous)
        self.assertFalse(target.exists())
        self.assertEqual(preview["reuse"], ["DOS", "WIN"])
        self.assertEqual(preview["rebuild"], [])
        self.assertEqual(preview, targets.save_impact(self.plan, self.previous, target))
        self.assertEqual(preview, read_json(target))
        self.baseline_compare(0)
        for output in (target, self.edits, self.dep, self.plan, self.previous / "inside"):
            with self.assertRaises((OSError, ValueError)):
                targets.save_impact(self.plan, self.previous, output)
        for output in (self.previous, self.previous / "sub", self.root):
            with self.assertRaises(ToolkitError):
                targets.build_targets(self.plan, output, baseline=self.previous)

    def test_mapped_identity_change_rebuilds_even_when_target_text_matches(self):
        a, b = "s:message:0", "s:message:1"
        approved = {"line-1": "SAME", "line-2": "SAME"}
        atomic_json(self.edits, approved)
        for row in self.entries.values():
            row["records"] = {"line-1": a, "line-2": b}
        self.write_plan()
        self.previous = self.root / "mapped"
        targets.build_targets(self.plan, self.previous)
        self.assertEqual(targets.preview_impact(self.plan, self.previous)["rebuild"], [])
        self.entries["WIN"]["records"] = {"line-2": b, "line-1": a}
        self.entries["DOS"]["records"] = {"line-2": a, "line-1": b}
        self.write_plan()
        report = targets.preview_impact(self.plan, self.previous)
        self.assertEqual(report["targets"]["DOS"]["reason"], "record-mapping-change")
        self.assertEqual(report["reuse"], ["WIN"])
        self.baseline_compare(1)
        self.assertEqual(
            (self.previous / "DOS/stream.bin").read_bytes(), (self.root / "inc/DOS/stream.bin").read_bytes()
        )

    def test_op_evidence_drift_and_invalid_spec_never_reuse(self):
        spec = read_json(SPEC)
        path = self.root / "custom.json"
        proof = self.root / spec["evidence"][0]["path"]
        proof.write_bytes(b"new opcode evidence")
        spec["evidence"][0]["sha256"] = sha256_file(proof)
        atomic_json(path, spec)
        self.entries["WIN"]["spec"] = str(path)
        self.write_plan()
        snapshot = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        impact = targets.preview_impact(self.plan, self.previous)
        self.assertEqual(impact["rebuild"], ["WIN"])
        self.assertEqual(impact["reuse"], ["DOS"])
        self.assertEqual(snapshot, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.baseline_compare(1)
        proof.write_bytes(b"altered evidence")
        with self.assertRaisesRegex(ValueError, "evidence"):
            targets.preview_impact(self.plan, self.previous)
        failed = self.root / "failure"
        with self.assertRaisesRegex(ValueError, "evidence"):
            targets.build_targets(self.plan, failed, baseline=self.previous)
        self.assertFalse(failed.exists())

    def test_one_dependency_changed(self):
        atomic_json(self.dep, {"speaker": "B"})
        preview = targets.preview_impact(self.plan, self.previous)
        self.assertEqual(preview["rebuild"], ["DOS"])
        self.assertEqual(preview["reuse"], ["WIN"])
        self.baseline_compare(1)

    def test_unknown_plan_extension_disables_reuse(self):
        self.entries["WIN"]["untested"] = True
        del self.entries["DOS"]
        self.write_plan()
        preview = targets.preview_impact(self.plan, self.previous)
        self.assertEqual(preview["removed_targets"], ["DOS"])
        self.assertEqual(preview["rebuild"], ["WIN"])
        self.baseline_compare(1)

    def test_reject_corrupt_baselines_and_matching_tamper_hashes(self):
        self.assertEqual(targets.preview_impact(self.plan, self.root / "missing")["reuse"], [])
        manifest = self.previous / "targets.json"
        before = manifest.read_bytes()
        for bad in (b"broken", b"{}", b'{"format": "pc98-targets-v1", "ok": true, "targets": 0}'):
            manifest.write_bytes(bad)
            self.assertEqual(targets.preview_impact(self.plan, self.previous)["reuse"], [])
        manifest.write_bytes(before)
        old = read_json(manifest)
        current_adapter = old["targets"]["WIN"]["adapter"]
        old["targets"]["WIN"]["adapter"] = "another-adapter"
        atomic_json(manifest, old)
        self.assertEqual(targets.preview_impact(self.plan, self.previous)["reuse"], ["DOS"])
        old["targets"]["WIN"]["adapter"] = current_adapter
        stream = self.previous / "WIN/stream.bin"
        original = stream.read_bytes()
        stream.write_bytes(original[:1] + b"x" + original[2:])
        old["targets"]["WIN"]["sha256"] = sha256_file(stream)
        atomic_json(manifest, old)
        self.assertEqual(targets.preview_impact(self.plan, self.previous)["reuse"], ["DOS"])
        stream.write_bytes(original)
        manifest.write_bytes(before)
        table = self.previous / "WIN/relocation.json"
        table.write_bytes(b"{}")
        self.assertEqual(targets.preview_impact(self.plan, self.previous)["rebuild"], ["WIN"])
        old = read_json(manifest)
        old["targets"]["WIN"]["map_sha256"] = sha256_file(table)
        atomic_json(manifest, old)
        self.baseline_compare(1)

    def test_changed_text_and_moved_addresses(self):
        atomic_json(self.edits, {"s:message:0": "MORE"})
        p = targets.preview_impact(self.plan, self.previous)["targets"]["WIN"]
        self.assertEqual((p["changed"], p["moved"]), (["s:message:0"], []))
        self.assertIn("speaker", p["checks"])
        self.assertNotIn("addresses", p["checks"])
        atomic_json(self.edits, {"s:message:0": "AAA", "s:message:1": "LONG"})
        p = targets.preview_impact(self.plan, self.previous)["targets"]["WIN"]
        self.assertEqual(p["estimated_bytes"], p["old_bytes"])
        self.assertIn("s:halt:0", p["moved"])
        self.assertIn("save-returns", p["checks"])
        self.baseline_compare(2)

    def test_capacity_rechecked_and_failure_leaves_no_output(self):
        self.entries["DOS"]["capacity"] = 27
        self.write_plan()
        report = targets.preview_impact(self.plan, self.previous)
        self.assertFalse(report["ok"])
        self.assertEqual(report["targets"]["DOS"]["reason"], "capacity-exceeded")
        out = self.root / "bad"
        with self.assertRaisesRegex(ValueError, "capacity"):
            targets.build_targets(self.plan, out, baseline=self.previous)
        self.assertFalse(out.exists())
        self.entries["DOS"]["dependencies"] = {"bad": False}
        self.write_plan()
        with self.assertRaisesRegex(ValueError, "dependency"):
            targets.preview_impact(self.plan, self.previous)
