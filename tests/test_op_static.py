# SPDX-License-Identifier: GPL-2.0-only
"""OP checks replay actual encoded streams, including balanced control corruption."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from helpers import SKILLS, cli, dump, options

sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
import helpers as suite

from pc98_toolkit import audit_ops
from pc98_toolkit.engine_adapter import (
    AdapterError,
    EngineAdapter,
    Reference,
    StructuralFixup,
    Token,
    verify_packed_readback,
)


class ByteAdapter(EngineAdapter):
    adapter_id = "test-byte-ops-v1"

    def __init__(self, mapping=None):
        self.mapping = mapping or {}

    def decode_next(self, data, offset, state):
        if data[offset] == 0:
            return Token(
                "control", offset, 1, data[offset : offset + 1], name="end", metadata={"id": "end", "opcode": 0}
            )
        if data[offset] == 0xF0:
            if offset + 2 > len(data):
                raise ValueError("truncated wait")
            count = state.get("wait", 0)
            state["wait"] = count + 1
            return Token(
                "control",
                offset,
                2,
                data[offset : offset + 2],
                name="wait",
                metadata={"id": "wait:" + str(count), "opcode": 0xF0, "frames": data[offset + 1]},
            )
        if data[offset : offset + 2] == b"\x81\xf0":
            return Token("text", offset, 2, b"\x81\xf0", text="甲")
        if data[offset : offset + 2] == b"\xaa\xbb":
            return Token(
                "control", offset, 2, b"\xaa\xbb", name="combined", metadata={"id": "combined", "opcode": "aabb"}
            )
        return Token("text", offset, 1, data[offset : offset + 1], text=chr(data[offset]))

    def encode_text(self, text, token):
        return b"".join(self.mapping.get(char, char.encode("latin1", errors="replace")) for char in text)


class OpAdapterTests(unittest.TestCase):
    def test_stale_spans_do_not_certify_different_source_or_target_bytes(self):
        adapter = ByteAdapter()
        source = adapter.parse(b"A\0")
        target = adapter.parse(b"B\0")
        report = adapter.audit_rebuild(b"A\0", b"Z\0", {0: "B"}, target_tokens=target)
        self.assertFalse(report["ok"])
        self.assertEqual(report["problems"][0]["check"], "parse")
        self.assertFalse(adapter.audit_rebuild(b"Z\0", b"B\0", {0: "B"}, source_tokens=source)["ok"])
        with self.assertRaisesRegex(AdapterError, "bytes"):
            adapter.rebuild(b"Z\0", {}, tokens=source)
        with self.assertRaisesRegex(AdapterError, "bytes"):
            adapter.verify_rebuild(b"A\0", b"Z\0", target_tokens=target)
        for broken in (target[1:], target[:1], target + target, []):
            with self.subTest(broken=broken):
                self.assertFalse(adapter.audit_rebuild(b"A\0", b"B\0", {0: "B"}, target_tokens=broken)["ok"])
        for offset in (1, 5):
            with self.assertRaisesRegex(AdapterError, "translation keys"):
                adapter.rebuild(b"A\0", {offset: "B"})
        self.assertTrue(
            adapter.audit_rebuild(b"A\0", b"B\0", {0: "B"}, source_tokens=source, target_tokens=target)["ok"]
        )

    def test_packed_readback_compares_boundaries_and_both_decoders(self):
        payload = b"AB\0\0C"
        expected = [b"AB", b"", b"C"]

        def decode(data: bytes) -> list[bytes]:
            self.assertEqual(data, payload)
            return data.split(b"\0")

        static = verify_packed_readback(payload, expected, decode=decode)
        self.assertFalse(static["engine_checked"])
        result = verify_packed_readback(payload, expected, decode=decode, engine_decode=lambda data: iter(decode(data)))
        self.assertTrue(result["engine_checked"])
        self.assertEqual((result["consumer_units"], result["consumer_bytes"]), (3, 3))
        other = [b"A", b"B", b"C"]
        changed = verify_packed_readback(payload, other, decode=lambda _: other)
        self.assertNotEqual(changed["consumer_sha256"], result["consumer_sha256"])
        with self.assertRaisesRegex(AdapterError, "adapter.*unit 0"):
            verify_packed_readback(payload, other, decode=decode)
        for events in (expected[:-1], expected + [b""], expected[::-1], other):
            with self.subTest(events=events), self.assertRaisesRegex(AdapterError, "engine readback"):
                verify_packed_readback(payload, expected, decode=decode, engine_decode=Mock(return_value=events))
        with self.assertRaisesRegex(AdapterError, "separate"):
            verify_packed_readback(payload, expected, decode=decode, engine_decode=decode)
        with self.assertRaisesRegex(AdapterError, "nonempty"):
            verify_packed_readback(payload, [], decode=decode)
        with self.assertRaisesRegex(AdapterError, "must be bytes"):
            verify_packed_readback(payload, b"abc", decode=decode)  # type: ignore[arg-type]

    def test_programming_errors_propagate_instead_of_becoming_audit_findings(self):
        with self.assertRaisesRegex(ValueError, "truncated wait"):
            ByteAdapter().parse(b"\xf0")

        class BrokenDecoder(ByteAdapter):
            def decode_next(self, data, offset, state):
                raise KeyError("decoder contract bug")

        class BrokenEncoder(ByteAdapter):
            def encode_text(self, text, token):
                raise TypeError("encoder contract bug")

        with self.assertRaisesRegex(KeyError, "decoder contract bug"):
            BrokenDecoder().audit_rebuild(b"A", b"B", {0: "B"})
        with self.assertRaisesRegex(TypeError, "encoder contract bug"):
            BrokenEncoder().audit_rebuild(b"A", b"B", {0: "B"})

    def test_reference_targets_are_computed_once_per_stream_and_not_cached_across_calls(self):
        class CountingAdapter(EngineAdapter):
            parse_count = 0
            broken = False

            def parse(self, data):
                self.parse_count += 1
                return super().parse(data)

            def decode_next(self, data, offset, state):
                return Token(
                    "text", offset, 1, data[offset : offset + 1], text=chr(data[offset]), metadata={"id": str(offset)}
                )

            def encode_text(self, text, token):
                return text.encode("ascii")

            def references(self, data, *, tokens=None, rebuilt=False):
                return [Reference(str(i), "target", "missing" if self.broken else str(i)) for i in range(len(data))]

        adapter = CountingAdapter()
        self.assertEqual(adapter.rebuild(b"A", {0: "B"}), b"B")
        for count in (10, 1000):
            adapter.parse_count = 0
            adapter.verify_rebuild(b"A" * count, b"A" * count)
            self.assertEqual(adapter.parse_count, 2)
        adapter.broken = True
        with self.assertRaisesRegex(AdapterError, "validated record identity"):
            adapter.verify_rebuild(b"A", b"A")

    def test_opcode_codepoint_and_cross_character_sequence_are_rejected(self):
        for mapping, translation in (({"甲": b"\xf0\x02"}, "甲"), ({"甲": b"\xaa", "乙": b"\xbb"}, "甲乙")):
            adapter = ByteAdapter(mapping)
            original = b"A\xf0\x02B\0"
            rebuilt = adapter.rebuild(original, {0: translation})
            report = adapter.audit_rebuild(original, rebuilt, {0: translation})
            self.assertFalse(report["ok"])
            self.assertFalse(report["checks"]["encoded_text"])
            self.assertFalse(report["checks"]["controls"])

    def test_opcode_looking_trail_byte_is_safe_when_the_real_parser_consumes_a_glyph(self):
        adapter = ByteAdapter({"甲": b"\x81\xf0"})
        original = b"A\xf0\x02B\0"
        rebuilt = adapter.rebuild(original, {0: "甲"})
        report = adapter.audit_rebuild(original, rebuilt, {0: "甲"})
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["source_controls"], 2)

    def test_deleted_source_op_cannot_be_replaced_by_an_identical_op_inside_text(self):
        adapter = ByteAdapter({"甲": b"\xf0\x02"})
        original = b"A\xf0\x02B\0"
        corrupted = b"\xf0\x02B\0"
        adapter.verify_rebuild(original, corrupted)  # The old control-only comparison cannot detect this.
        report = adapter.audit_rebuild(original, corrupted, {0: "甲"})
        self.assertFalse(report["ok"])
        self.assertFalse(report["checks"]["encoded_text"])

    def test_text_lead_byte_cannot_swallow_the_following_control(self):
        adapter = ByteAdapter({"甲": b"\x81"})
        original = b"A\xf0\x02B\0"
        report = adapter.audit_rebuild(original, adapter.rebuild(original, {0: "甲"}), {0: "甲"})
        self.assertFalse(report["ok"])
        self.assertTrue(any("boundary" in item["error"] for item in report["problems"]))

    def test_control_loss_insertion_order_and_operands_are_compared_with_source(self):
        adapter = ByteAdapter()
        original = b"A\xf0\x02B\xf0\x03C\0"
        for corrupted in (
            b"AB\xf0\x03C\0",
            b"A\xf0\x02B\xf0\x03C\xf0\x02\0",
            b"A\xf0\x03B\xf0\x02C\0",
            b"A\xf0\x04B\xf0\x03C\0",
        ):
            report = adapter.audit_rebuild(original, corrupted, {})
            self.assertFalse(report["checks"]["controls"], corrupted)

    def test_declared_relocation_keeps_opcode_and_semantic_target(self):
        adapter = suite.PointerAdapter()
        old = b"\xf0\x04AB\0"
        good = b"\xf0\x05ABC\0"
        fixup = StructuralFixup("jump", old[:2], good[:2], "relocate end target")
        report = adapter.audit_rebuild(old, good, {2: "ABC"}, fixups=(fixup,))
        self.assertTrue(report["ok"], report)
        bad = b"\xf0\x02ABC\0"
        self.assertFalse(
            adapter.audit_rebuild(
                old, bad, {2: "ABC"}, fixups=(StructuralFixup("jump", old[:2], bad[:2], "wrong target"),)
            )["ok"]
        )
        invalid = b"\xf0\xffAB\0"
        self.assertFalse(adapter.audit_rebuild(invalid, invalid, {})["ok"])

    def test_project_verifier_called_once_per_stream(self):
        class ProjectVerifier(ByteAdapter):
            verifications = 0
            parses = 0

            def parse(self, data):
                self.parses += 1
                return super().parse(data)

            def verify_rebuild(self, original, rebuilt, *, source_tokens=None, target_tokens=None, **kwargs):
                self.verifications += 1
                super().verify_rebuild(
                    original, rebuilt, source_tokens=source_tokens, target_tokens=target_tokens, **kwargs
                )

        adapter = ProjectVerifier()
        result = adapter.audit_rebuild(b"A\xf0\x02B\0", b"A\xf0\x03B\0", {})
        self.assertFalse(result["checks"]["controls"])
        self.assertEqual((adapter.verifications, adapter.parses), (2, 3))

    def test_inline_controls_and_unknown_records_cannot_disappear(self):
        class Inline(EngineAdapter):
            def decode_next(self, data, offset, state):
                return Token("text", 0, len(data), data, text=data.decode("ascii"))

            def encode_text(self, text, token):
                return text.encode("ascii")

        self.assertTrue(Inline().audit_rebuild(b"A\n", b"B\n", {0: "B\n"})["ok"])
        report = Inline().audit_rebuild(b"A\nB\tC", b"XYZ", {0: "XYZ"})
        self.assertFalse(report["ok"])
        self.assertIn("inline control", report["problems"][0]["error"])

        class Unknown(ByteAdapter):
            def decode_next(self, data, offset, state):
                return Token("unknown", offset, 1, data[offset : offset + 1])

        self.assertFalse(Unknown().audit_rebuild(b"Q", b"R", {})["ok"])


class OpReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-op-report-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = suite.fixture(self.root)
        row = self.data["files"][0]["records"][1]
        row.update(translation_draft="Beta", translation_final="Beta")
        self.master = dump(self.root / "master.json", self.data)
        self.terms = dump(self.root / "terms.json", suite.term_data())

    def project_for_report(self, report_path):
        project = suite.projects.create("test", dependencies={"pack": []})
        path = self.root / "project.json"
        for role, source in [
            ("text_manifest", self.master),
            ("rebuilt", self.root / "op-rebuilt/F0.BIN"),
            ("op_static_report", report_path),
        ]:
            suite.projects.add_artifact(project, path, role, source)
        return project, path

    def test_report_must_cover_the_profile_and_every_declared_dependency(self):
        report_path = suite.make_op_report(self.root, self.data)
        profile_path = self.root / "op-profile.json"
        profile = options.read_json(profile_path)
        helper = self.root / "helper.dat"
        helper.write_bytes(b"helper")
        profile["dependencies"] = [{"path": helper.name, "sha256": suite.tm.digest(helper.read_bytes())}]
        dump(profile_path, profile)
        report = audit_ops.audit(self.master, self.root, self.root / "op-rebuilt", profile_path)
        dump(report_path, report)
        self.assertTrue(audit_ops.validate_report(report_path, self.data)["ok"])
        partial = copy.deepcopy(report)
        partial["inputs"] = [item for item in partial["inputs"] if item["role"] != "adapter_dependency"]
        swapped = copy.deepcopy(report)
        other = self.root / "other.dat"
        other.write_bytes(helper.read_bytes())
        next(e for e in swapped["inputs"] if e["role"] == "adapter_dependency")["path"] = str(other)
        duplicate = copy.deepcopy(report)
        duplicate["inputs"].append(duplicate["inputs"][0])
        missing_encoding = copy.deepcopy(report)
        del missing_encoding["encoding"]
        for case, value in [
            ("omitted", partial),
            ("wrong path", swapped),
            ("duplicate", duplicate),
            ("no encoding", missing_encoding),
            ("wrong encoding", dict(report, encoding="utf-8")),
        ]:
            with self.subTest(case=case):
                dump(report_path, value)
                self.assertEqual(audit_ops.validate_report(report_path, self.data)["status"], "unverified")
        helper.write_bytes(b"changed")
        dump(report_path, partial)
        project, path = self.project_for_report(report_path)
        self.assertFalse(suite.projects.op_gate(project, path)["ok"])
        with self.assertRaisesRegex(ValueError, "OP static"):
            suite.projects.set_stage(project, path, "pack", "complete", ["text_manifest"])

    def test_nested_report_errors_are_unverified_at_both_entry_points(self):
        report_path = suite.make_op_report(self.root, self.data)
        report = options.read_json(report_path)
        project, path = self.project_for_report(report_path)
        for key, value in [
            ("inputs", [None]),
            ("inputs", [{}]),
            ("files", [None]),
            ("files", [dict(report["files"][0], checks=None)]),
            ("inputs", [dict(report["inputs"][0], role="override")]),
        ]:
            with self.subTest(field=key, value=value):
                dump(report_path, {**report, key: value})
                for result in (
                    audit_ops.validate_report(report_path, self.data),
                    suite.projects.op_gate(project, path),
                ):
                    self.assertEqual(result["status"], "unverified")
                    self.assertTrue(result["problems"])
        report["ok"] = False
        report["files"][0]["ok"] = False
        report["files"][0]["problems"] = [{"error": "invalid operand"}]
        dump(report_path, report)
        failed = audit_ops.validate_report(report_path, self.data)
        self.assertEqual(failed["status"], "failed")
        self.assertIn("invalid operand", str(failed["problems"]))

    def test_uppercase_master_and_single_report_read(self):
        self.data["files"][0]["sha256"] = self.data["files"][0]["sha256"].upper()
        dump(self.master, self.data)
        report_path = suite.make_op_report(self.root, self.data)
        project, path = self.project_for_report(report_path)
        watched = {report_path.resolve(), (self.root / "op-rebuilt/F0.BIN").resolve()}
        reads = []
        original_open = Path.open

        def tracked_open(source, *args, **kwargs):
            if source.resolve() in watched:
                reads.append(source.resolve())
            return original_open(source, *args, **kwargs)

        with patch.object(Path, "open", tracked_open):
            result = suite.projects.verify(project, path)["op_static"]
        self.assertTrue(result["ok"], result)
        self.assertCountEqual(reads, watched)
        self.assertEqual(result["sha256"], suite.tm.digest(report_path.read_bytes()))

    def test_programming_errors_in_report_verification_propagate(self):
        report_path = suite.make_op_report(self.root, self.data)
        for error in (KeyError, TypeError):
            with self.subTest(error=error), patch.object(audit_ops, "effective_projection", side_effect=error("bug")):
                with self.assertRaisesRegex(error, "bug"):
                    audit_ops.validate_report(report_path, self.data)

    def test_invalid_external_layer_is_an_input_error(self):
        report_path = suite.make_op_report(self.root, self.data)
        layer = dump(self.root / "override.json", [{}])
        report = options.read_json(report_path)
        layer_hash = suite.tm.digest(layer.read_bytes())
        report["inputs"].append(dict(role="override", order=0, path=str(layer), sha256=layer_hash))
        report["override_sha256"] = [layer_hash]
        dump(report_path, report)
        result = audit_ops.validate_report(report_path, self.data, [layer])
        self.assertEqual(result["status"], "unverified")
        self.assertIn("override", result["problems"][0])

    def test_project_reuses_declared_map_and_ordered_layers_while_translation_checks_its_own(self):
        layer = dump(
            self.root / "override.json",
            [
                {
                    "id": "f0:text",
                    "translation_final": "Gamma",
                    "source_sha256": suite.tm.digest(b"Alpha"),
                    "expected_translation_sha256": suite.tm.digest(b"Beta"),
                }
            ],
        )
        report_path = suite.make_op_report(self.root, self.data, overrides=[layer])
        profile_path = self.root / "op-profile.json"
        profile = options.read_json(profile_path)
        font = dump(self.root / "map.json", {})
        profile["font_map"] = {"path": font.name, "sha256": suite.tm.digest(font.read_bytes())}
        dump(profile_path, profile)
        report = audit_ops.audit(self.master, self.root, self.root / "op-rebuilt", profile_path, [layer])
        dump(report_path, report)
        project, path = self.project_for_report(report_path)
        self.assertTrue(suite.projects.op_gate(project, path)["ok"])
        self.data["files"][0]["records"][1]["translation_draft"] = "Updated draft"
        self.assertTrue(audit_ops.validate_report(report_path, self.data, [layer], font_map=font)["ok"])
        self.assertFalse(audit_ops.validate_report(report_path, self.data, [layer])["ok"])
        self.assertFalse(audit_ops.validate_report(report_path, self.data, font_map=font)["ok"])
        next(item for item in report["inputs"] if item["role"] == "override")["order"] = 1
        dump(report_path, report)
        self.assertEqual(suite.projects.op_gate(project, path)["status"], "unverified")

    def test_report_binds_all_streams_actual_translations_map_and_adapter(self):
        report_path = suite.make_op_report(self.root, self.data)
        self.assertTrue(suite.op_audit.validate_report(report_path, self.data, encoding="shift_jis")["ok"])
        changed = copy.deepcopy(self.data)
        changed["files"][0]["records"][1]["translation_final"] = "Other"
        self.assertFalse(suite.op_audit.validate_report(report_path, changed, encoding="shift_jis")["ok"])
        self.assertFalse(suite.op_audit.validate_report(report_path, self.data, encoding="utf-8")["ok"])
        rebuilt = self.root / "op-rebuilt/F0.BIN"
        rebuilt.write_bytes(b"\x01bad\0")
        self.assertFalse(suite.op_audit.validate_report(report_path, self.data)["ok"])

    def test_missing_or_partial_op_evidence_never_passes_a_static_translation_audit(self):
        result = suite.unified.audit(self.master, self.terms, skip_second_pass_and_review=True)
        self.assertTrue(result["mechanical"]["ok"])
        self.assertFalse(result["ok"])
        self.assertEqual(result["op_static"]["status"], "unverified")
        report_path = suite.make_op_report(self.root, self.data)
        self.assertTrue(
            suite.unified.audit(self.master, self.terms, skip_second_pass_and_review=True, op_report=report_path)["ok"]
        )
        partial = json.loads(report_path.read_text())
        partial["files"] = []
        dump(report_path, partial)
        self.assertFalse(
            suite.unified.audit(self.master, self.terms, skip_second_pass_and_review=True, op_report=report_path)["ok"]
        )

    def test_configured_static_audit_runs_with_dynamic_checks_disabled(self):
        report_path = suite.make_op_report(self.root, self.data)
        config = dump(
            self.root / "config.json",
            {
                "format": options.CONFIG_FORMAT,
                "skill": "translate-pc98-text",
                "options": {
                    "allow_runtime_checks": False,
                    "skip_second_pass_and_review": True,
                    "op_report": str(report_path),
                },
                "context": {},
            },
        )
        cli(
            SKILLS / "translate-pc98-text/scripts/audit_translation.py",
            "--manifest",
            self.master,
            "--terminology",
            self.terms,
            "--report",
            self.root / "audit.json",
            "--config",
            config,
        )
        self.assertTrue(options.read_json(self.root / "audit.json")["static_checks_complete"])

    def test_empty_reserved_table_is_unverified_instead_of_a_false_pass(self):
        csv_path = self.root / "text.csv"
        suite.tm.export_views(self.data, csv_path, self.root / "controls.json")
        result = cli(
            SKILLS / "build-pc98-text-toolchain/scripts/pc98_text_tool.py", "audit", "--csv", csv_path, expected=1
        )
        self.assertFalse(json.loads(result.stdout)["ok"])

    def test_stale_profile_invalidates_all_dependent_stages_in_one_pass(self):
        path = self.root / "project.json"
        graph = {
            "next": ["custom"],
            "custom": ["playtest"],
            "playtest": ["parser_verify"],
            "parser_verify": ["pack"],
            "pack": [],
            "running": ["custom"],
            "side": [],
        }
        data = suite.projects.create("fixture", dependencies=graph, evidence_policy="trust-ai")
        report = suite.make_op_report(self.root, self.data)
        for role, source in [
            ("text_manifest", self.master),
            ("rebuilt", self.root / "op-rebuilt/F0.BIN"),
            ("op_static_report", report),
        ]:
            suite.projects.add_artifact(data, path, role, source)
        for stage in ("pack", "parser_verify", "playtest", "custom", "side"):
            suite.projects.set_stage(data, path, stage, "complete", ["text_manifest"])
        suite.projects.set_stage(data, path, "running", "in_progress", [])
        self.assertTrue(suite.projects.verify(data, path)["ok"])
        profile = self.root / "op-profile.json"
        profile.write_bytes(profile.read_bytes() + b" ")
        before = copy.deepcopy(data)
        result = suite.projects.verify(data, path)
        self.assertEqual(set(result["stale_stages"]), {"pack", "parser_verify", "playtest", "custom", "running"})
        with self.assertRaisesRegex(ValueError, "dependency"):
            suite.projects.set_stage(data, path, "next", "complete", ["text_manifest"])
        self.assertEqual(data, before)
        suite.projects.invalidate(data, path)
        self.assertEqual(data["stages"]["custom"]["status"], "stale")
        self.assertEqual(data["stages"]["side"]["status"], "complete")

    def test_release_gate_rejects_missing_or_stale_op_evidence(self):
        path = self.root / "project.json"
        data = suite.projects.create(
            "fixture",
            dependencies={"baseline": [], "parser_verify": ["baseline"], "release": ["parser_verify"]},
            evidence_policy="trust-ai",
        )
        suite.projects.add_artifact(data, path, "text_manifest", self.master)
        suite.projects.set_stage(data, path, "baseline", "complete", ["text_manifest"])
        with self.assertRaisesRegex(ValueError, "OP static"):
            suite.projects.set_stage(data, path, "parser_verify", "complete", ["text_manifest"])
        op_report = suite.make_op_report(self.root, self.data)
        suite.projects.add_artifact(data, path, "rebuilt_stream", self.root / "op-rebuilt/F0.BIN", ["text_manifest"])
        suite.projects.add_artifact(data, path, "op_static_report", op_report, ["text_manifest", "rebuilt_stream"])
        for stage in ("parser_verify", "release"):
            suite.projects.set_stage(data, path, stage, "complete", ["op_static_report"])
        self.assertTrue(suite.projects.verify(data, path)["ready"])
        (self.root / "op-rebuilt/F0.BIN").write_bytes(b"\x01bad\0")
        before = copy.deepcopy(data)
        self.assertFalse(suite.projects.verify(data, path)["ready"])
        self.assertEqual(data, before)
