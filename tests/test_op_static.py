# SPDX-License-Identifier: GPL-2.0-only
"""OP checks replay actual encoded streams, including balanced control corruption."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from test_run_options import SKILLS, cli, dump, options
sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
import test_pc98_suite as suite
from engine_adapter import AdapterError, EngineAdapter, Reference, Token, StructuralFixup


class ByteAdapter(EngineAdapter):
    adapter_id = "test-byte-ops-v1"

    def __init__(self, mapping=None):
        self.mapping = mapping or {}

    def decode_next(self, data, offset, state):
        if data[offset] == 0:
            return Token("control", offset, 1, data[offset:offset + 1], name="end", metadata={"id": "end", "opcode": 0})
        if data[offset] == 0xF0:
            if offset + 2 > len(data):raise ValueError("truncated wait")
            count = state.get("wait", 0);state["wait"] = count + 1
            return Token("control", offset, 2, data[offset:offset + 2], name="wait", metadata={"id": "wait:" + str(count), "opcode": 0xF0, "frames": data[offset + 1]})
        if data[offset:offset + 2] == b"\x81\xf0":
            return Token("text", offset, 2, b"\x81\xf0", text="甲")
        if data[offset:offset + 2] == b"\xaa\xbb":
            return Token("control", offset, 2, b"\xaa\xbb", name="combined", metadata={"id": "combined", "opcode": "aabb"})
        return Token("text", offset, 1, data[offset:offset + 1], text=chr(data[offset]))

    def encode_text(self, text, token):
        return b"".join(self.mapping.get(char, char.encode("latin1", errors="replace")) for char in text)


class OpAdapterTests(unittest.TestCase):
    def test_programming_errors_propagate_instead_of_becoming_audit_findings(self):
        class BrokenDecoder(ByteAdapter):
            def decode_next(self, data, offset, state):
                raise KeyError('decoder contract bug')

        class BrokenEncoder(ByteAdapter):
            def encode_text(self, text, token):
                raise TypeError('encoder contract bug')

        with self.assertRaisesRegex(KeyError, 'decoder contract bug'):
            BrokenDecoder().audit_rebuild(b'A', b'B', {0: 'B'})
        with self.assertRaisesRegex(TypeError, 'encoder contract bug'):
            BrokenEncoder().audit_rebuild(b'A', b'B', {0: 'B'})

    def test_reference_targets_are_computed_once_per_stream_and_not_cached_across_calls(self):
        class CountingAdapter(EngineAdapter):
            parse_count = 0
            broken = False

            def parse(self, data):
                self.parse_count += 1
                return super().parse(data)

            def decode_next(self, data, offset, state):
                return Token('text', offset, 1, data[offset:offset + 1], text=chr(data[offset]),
                             metadata={'id': str(offset)})

            def encode_text(self, text, token):
                return text.encode('ascii')

            def references(self, data):
                return [Reference(str(i), 'target', 'missing' if self.broken else str(i)) for i in range(len(data))]

        adapter = CountingAdapter()
        for count in (10, 1000):
            adapter.parse_count = 0
            adapter.verify_rebuild(b'A' * count, b'A' * count)
            self.assertEqual(adapter.parse_count, 4)
        adapter.broken = True
        with self.assertRaisesRegex(AdapterError, 'validated record identity'):
            adapter.verify_rebuild(b'A', b'A')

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
        adapter = ByteAdapter(); original = b"A\xf0\x02B\xf0\x03C\0"
        for corrupted in (b"AB\xf0\x03C\0", b"A\xf0\x02B\xf0\x03C\xf0\x02\0",
                          b"A\xf0\x03B\xf0\x02C\0", b"A\xf0\x04B\xf0\x03C\0"):
            report = adapter.audit_rebuild(original, corrupted, {})
            self.assertFalse(report["checks"]["controls"], corrupted)

    def test_declared_relocation_keeps_opcode_and_semantic_target(self):
        adapter = suite.PointerAdapter(); old = b"\xf0\x04AB\0"; good = b"\xf0\x05ABC\0"
        fixup = StructuralFixup("jump", old[:2], good[:2], "relocate end target")
        report = adapter.audit_rebuild(old, good, {2: "ABC"}, fixups=(fixup,))
        self.assertTrue(report["ok"], report)
        bad = b"\xf0\x02ABC\0"
        self.assertFalse(adapter.audit_rebuild(old, bad, {2: "ABC"}, fixups=(StructuralFixup("jump", old[:2], bad[:2], "wrong target"),))["ok"])
        invalid = b'\xf0\xffAB\0'
        self.assertFalse(adapter.audit_rebuild(invalid,invalid,{})['ok'])

    def test_project_verifier_cannot_replace_generic_control_checks(self):
        class ProjectVerifier(ByteAdapter):
            def verify_rebuild(self, original, rebuilt, **kwargs):
                pass

        result = ProjectVerifier().audit_rebuild(b'A\xf0\x02B\0', b'A\xf0\x03B\0', {})
        self.assertFalse(result['checks']['controls'])

    def test_inline_controls_and_unknown_records_cannot_disappear(self):
        class Inline(EngineAdapter):
            def decode_next(self, data, offset, state):
                return Token("text", 0, len(data), data, text=data.decode("ascii"))
            def encode_text(self, text, token):return text.encode("ascii")
        report = Inline().audit_rebuild(b"A\nB\tC", b"XYZ", {0: "XYZ"})
        self.assertFalse(report["ok"])
        self.assertIn("inline control", report["problems"][0]["error"])
        class Unknown(ByteAdapter):
            def decode_next(self, data, offset, state):return Token("unknown", offset, 1, data[offset:offset + 1])
        self.assertFalse(Unknown().audit_rebuild(b"Q", b"R", {})["ok"])


class OpReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-op-report-"); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = suite.fixture(self.root)
        row = self.data["files"][0]["records"][1]
        row.update(translation_draft="Beta", translation_final="Beta")
        self.master = dump(self.root / "master.json", self.data)
        self.terms = dump(self.root / "terms.json", suite.term_data())

    def test_report_binds_all_streams_actual_translations_map_and_adapter(self):
        report_path = suite.make_op_report(self.root, self.data)
        self.assertTrue(suite.op_audit.validate_report(report_path, self.data, encoding="shift_jis")["ok"])
        changed = copy.deepcopy(self.data); changed["files"][0]["records"][1]["translation_final"] = "Other"
        self.assertFalse(suite.op_audit.validate_report(report_path, changed, encoding="shift_jis")["ok"])
        self.assertFalse(suite.op_audit.validate_report(report_path, self.data, encoding="utf-8")["ok"])
        rebuilt = self.root / "op-rebuilt/F0.BIN"; rebuilt.write_bytes(b"\x01bad\0")
        self.assertFalse(suite.op_audit.validate_report(report_path, self.data)["ok"])

    def test_missing_or_partial_op_evidence_never_passes_a_static_translation_audit(self):
        result = suite.unified.audit(self.master, self.terms, skip_second_pass_and_review=True)
        self.assertTrue(result["mechanical"]["ok"])
        self.assertFalse(result["ok"])
        self.assertEqual(result["op_static"]["status"], "unverified")
        report_path = suite.make_op_report(self.root, self.data)
        self.assertTrue(suite.unified.audit(self.master, self.terms, skip_second_pass_and_review=True, op_report=report_path)["ok"])
        partial = json.loads(report_path.read_text()); partial["files"] = []; dump(report_path, partial)
        self.assertFalse(suite.unified.audit(self.master, self.terms, skip_second_pass_and_review=True, op_report=report_path)["ok"])

    def test_configured_static_audit_runs_with_dynamic_checks_disabled(self):
        report_path = suite.make_op_report(self.root, self.data)
        config = dump(self.root / "config.json", {"format": options.CONFIG_FORMAT, "skill": "translate-pc98-text",
            "options": {"allow_runtime_checks": False, "skip_second_pass_and_review": True, "op_report": str(report_path)}, "context": {}})
        cli(SKILLS / "translate-pc98-text/scripts/audit_translation.py", "--manifest", self.master, "--terminology", self.terms,
            "--report", self.root / "audit.json", "--config", config)
        self.assertTrue(options.read_json(self.root / "audit.json")["static_checks_complete"])

    def test_empty_reserved_table_is_unverified_instead_of_a_false_pass(self):
        csv_path = self.root / "text.csv"; suite.tm.export_views(self.data, csv_path, self.root / "controls.json")
        result = cli(SKILLS / "build-pc98-text-toolchain/scripts/pc98_text_tool.py", "audit", "--csv", csv_path, expected=1)
        self.assertFalse(json.loads(result.stdout)["ok"])

    def test_stale_profile_invalidates_all_dependent_stages_in_one_pass(self):
        path = self.root / 'project.json'
        graph = {'next': ['custom'], 'custom': ['playtest'], 'playtest': ['parser_verify'],
                 'parser_verify': ['pack'], 'pack': [], 'running': ['custom'], 'side': []}
        data = suite.projects.create('fixture', dependencies=graph)
        report = suite.make_op_report(self.root, self.data)
        for role, source in [('text_manifest', self.master), ('rebuilt', self.root / 'op-rebuilt/F0.BIN'),
                             ('op_static_report', report)]:
            suite.projects.add_artifact(data, path, role, source)
        for stage in ('pack', 'parser_verify', 'playtest', 'custom', 'side'):
            suite.projects.set_stage(data, path, stage, 'complete', ['text_manifest'])
        suite.projects.set_stage(data, path, 'running', 'in_progress', [])
        self.assertTrue(suite.projects.verify(data, path)['ok'])
        profile = self.root / 'op-profile.json'
        profile.write_bytes(profile.read_bytes() + b' ')
        before = copy.deepcopy(data)
        result = suite.projects.verify(data, path)
        self.assertEqual(set(result['stale_stages']), {'pack', 'parser_verify', 'playtest', 'custom', 'running'})
        with self.assertRaisesRegex(ValueError, 'dependency'):
            suite.projects.set_stage(data, path, 'next', 'complete', ['text_manifest'])
        self.assertEqual(data, before)
        suite.projects.invalidate(data, path)
        self.assertEqual(data['stages']['custom']['status'], 'stale')
        self.assertEqual(data['stages']['side']['status'], 'complete')

    def test_release_gate_rejects_missing_or_stale_op_evidence(self):
        path = self.root / 'project.json'
        data = suite.projects.create('fixture', dependencies={'baseline': [], 'parser_verify': ['baseline'], 'release': ['parser_verify']})
        suite.projects.add_artifact(data,path,'text_manifest',self.master)
        suite.projects.set_stage(data,path,'baseline','complete',['text_manifest'])
        with self.assertRaisesRegex(ValueError,'OP static'):
            suite.projects.set_stage(data,path,'parser_verify','complete',['text_manifest'])
        op_report = suite.make_op_report(self.root,self.data)
        suite.projects.add_artifact(data,path,'rebuilt_stream',self.root/'op-rebuilt/F0.BIN',['text_manifest'])
        suite.projects.add_artifact(data,path,'op_static_report',op_report,['text_manifest','rebuilt_stream'])
        for stage in ('parser_verify','release'):
            suite.projects.set_stage(data,path,stage,'complete',['op_static_report'])
        self.assertTrue(suite.projects.verify(data,path)['ready'])
        (self.root/'op-rebuilt/F0.BIN').write_bytes(b'\x01bad\0')
        before = copy.deepcopy(data)
        self.assertFalse(suite.projects.verify(data,path)['ready'])
        self.assertEqual(data,before)
