# SPDX-License-Identifier: GPL-2.0-only
"""Exercise generated parsers and VM behavior against independent synthetic expectations."""

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/localize-game-text-two-pass/scripts"))
from text_structure import restore_text, split_text

sys.path.insert(0, str(ROOT / "skills/pc98-runtime"))
from pc98_toolkit import audit_ops, options, text_manifest
from pc98_toolkit.engine_adapter import AdapterError
from pc98_toolkit.io import atomic_json, read_json, sha256_file
from pc98_toolkit.static_adapter import SpecAdapter
from pc98_toolkit.static_interpreter import build, decode
from pc98_toolkit.static_op_spec import load_spec, validate_spec
from pc98_toolkit.static_vm import UNKNOWN, control_flow, evaluate, execute

CLI = ROOT / "skills/build-pc98-text-toolchain/scripts/static_interpreter.py"
EXAMPLE = ROOT / "examples/static-interpreter"


def rule(name, opcode, operands=(), flow=None, effects=(), **extra):
    return {
        "name": name,
        "kind": extra.pop("kind", "control"),
        "match": {"hex": opcode},
        "operands": list(operands),
        "semantics": {"effects": list(effects), "flow": flow or {"type": "next"}},
        "evidence": ["fixture"],
        **extra,
    }


class StaticInterpreterTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="pc98-static-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.model = self.root / "model"
        shutil.copytree(EXAMPLE, self.model)
        self.path = self.model / "op-spec.json"
        self.spec = read_json(self.path)
        self.data = (self.model / "SCENE.BIN").read_bytes()

    def adapter(self, data=None):
        atomic_json(self.path, self.spec if data is None else data)
        return SpecAdapter(load_spec(self.path), "SCENE.BIN")

    def cli(self, *args, script=CLI, expected=0):
        process = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(script), *map(str, args)],
            cwd=self.root,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(process.returncode, expected, process.stdout + process.stderr)
        return process

    def test_fixture_paths_call_return_events_and_unsigned_wrap(self):
        adapter = self.adapter()
        true = execute(adapter, self.data, initial_state={"choice": True})
        false = execute(adapter, self.data, initial_state={"choice": False})
        for result in (true, false):
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["call_stack"], [])
        self.assertEqual(true["state"], {"counter": 6, "elapsed": 2, "choice": True})
        self.assertEqual(false["state"], {"counter": 1, "elapsed": 0, "choice": False})
        self.assertEqual([e["text"] for e in true["events"] if e["kind"] == "text"], ["YES"])
        self.assertEqual([e["text"] for e in false["events"] if e["kind"] == "text"], ["NO"])
        self.assertEqual(
            [e["file_offset"] for e in true["events"] if e["kind"] != "wait"], [0, 2, 4, 12, 17, 23, 25, 20, 22]
        )
        wait = next(e for e in true["events"] if e["kind"] == "wait")
        self.assertEqual(wait["parameters"], {"frames": 2})
        self.assertEqual(true["events"][1]["state_after"]["counter"], 1)
        self.assertEqual(true["pc"], 22)
        self.assertEqual(false["pc"], 11)

    def test_missing_external_state_does_not_become_false(self):
        result = execute(self.adapter(), self.data)
        self.assertFalse(result["ok"])
        self.assertEqual((result["status"], result["pc"], result["steps"]), ("needs_input", 4, 3))
        self.assertIsNone(result["events"][-1]["taken"])
        self.assertEqual(result["unknown_state"], ["choice"])
        for state in ({"typo": True}, {"choice": 1}, {"counter": 256}, {"counter": -1}, {"choice": None}):
            with self.subTest(state=state), self.assertRaises(AdapterError):
                execute(self.adapter(), self.data, initial_state=state)

    def test_cfg_contains_both_branches_and_conservative_call_returns(self):
        result = control_flow(self.adapter(), self.data)
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["unreached_offsets"], [])
        edges = {(e["from"], e["to"], e["kind"]) for e in result["edges"]}
        self.assertTrue(
            {
                (4, 7, "fallthrough"),
                (4, 12, "taken"),
                (17, 23, "call"),
                (17, 20, "return_continuation"),
                (25, 20, "possible_return"),
            }
            <= edges
        )

    def test_middle_of_operand_and_eof_are_not_targets(self):
        for address in (5, len(self.data), 65535):
            with self.subTest(address=address):
                data = self.data[:5] + address.to_bytes(2, "little") + self.data[7:]
                graph = control_flow(self.adapter(), data)
                self.assertFalse(graph["complete"])
                self.assertTrue(any(p["kind"] == "invalid_target" for p in graph["problems"]))
                trace = execute(self.adapter(), data, initial_state={"choice": True})
                self.assertEqual(trace["status"], "invalid_target")
                self.assertFalse(trace["ok"])
                # A single successful path does not prove the entire graph.
                self.assertTrue(execute(self.adapter(), data, initial_state={"choice": False})["ok"])

    def test_triage_counts_one_first_failure_per_file_and_separates_bad_operands(self):
        folder = self.root / "scripts"
        (folder / "sub").mkdir(parents=True)
        (folder / "A.BIN").write_bytes(b"\x10\xff\xff\xab\xff\xab")
        (folder / "sub/B.BIN").write_bytes(b"\xff\xab\x10")
        (folder / "C.BIN").write_bytes(b"\x10")
        (folder / "D.BIN").write_bytes(self.data)
        (folder / "notes.txt").write_bytes(b"\xff\xab")
        report = self.root / "triage.json"
        args = (
            "triage",
            "--spec",
            self.path,
            "--input-dir",
            folder,
            "--glob",
            "**/*.BIN",
            "--prefix-bytes",
            2,
            "--samples",
            1,
            "--output",
        )
        self.cli(*args, report, expected=1)
        result = read_json(report)
        self.assertEqual((result["checked"], result["decoded"]), (4, 1))
        common, broken = result["groups"]
        self.assertEqual((common["prefix"], common["count"]), ("FFAB", 2))
        self.assertEqual(common["samples"], [{"file": "A.BIN", "offset": 2, "hex_offset": "0x2"}])
        self.assertEqual((broken["kind"], broken["prefix"]), ("invalid_operand", "10"))
        self.assertEqual(len(result["problems"]), 3)
        self.cli(*args, folder / "D.BIN", expected=2)
        self.assertEqual((folder / "D.BIN").read_bytes(), self.data)

    def test_unknown_bytes_remain_explicit_and_cannot_certify_op_audit(self):
        adapter = self.adapter()
        data = b"\xff\x00"
        result = decode(adapter, data, "SCENE.BIN")
        self.assertFalse(result["ok"])
        self.assertTrue(result["lossless_decode"])
        self.assertEqual(result["unknown_offsets"], [0])
        self.assertEqual(result["files"][0]["records"][0]["raw_hex"], "ff")
        self.assertEqual(execute(adapter, data)["status"], "unknown_opcode")
        self.assertFalse(adapter.audit_rebuild(data, data, {})["ok"])

    def test_partial_semantics_can_decode_but_never_count_as_execution_or_op_acceptance(self):
        self.spec["rules"][0]["semantics"] = None
        adapter = self.adapter()
        self.assertTrue(decode(adapter, b"\x00", "SCENE.BIN")["decode_complete"])
        self.assertFalse(decode(adapter, b"\x00", "SCENE.BIN")["semantics_complete"])
        self.assertEqual(execute(adapter, b"\x00")["status"], "unresolved_semantics")
        self.assertFalse(control_flow(adapter, b"\x00")["complete"])
        self.assertFalse(adapter.audit_rebuild(b"\x00", b"\x00", {})["ok"])
        receipt = build(self.path, self.root / "partial")
        self.assertTrue(receipt["ok"])
        self.assertFalse(receipt["semantics_complete"])

    def test_unknown_semantics_with_a_reason_stops_before_side_effects(self):
        self.spec["rules"][1]["semantics"]["flow"] = {"type": "unresolved", "reason": "native callback not modeled"}
        result = execute(self.adapter(), self.data, initial_state={"choice": True})
        self.assertEqual(result["status"], "unresolved_semantics")
        self.assertEqual(result["state"]["counter"], 0)
        self.assertIn("native callback", result["problems"][0]["reason"])

    def test_real_precedence_consumes_opcode_looking_trail_bytes(self):
        glyph = rule("glyph", "81", kind="text", text={"length": 2, "encoding": "cp932", "trail_ranges": [[64, 252]]})
        self.spec["rules"].insert(0, glyph)
        adapter = self.adapter()
        data = b"\x81\x40\x40\x02\x00"
        self.assertEqual([(t.name, t.length) for t in adapter.parse(data)], [("glyph", 2), ("wait", 2), ("halt", 1)])
        self.assertEqual(adapter.parse(data)[0].text, "\u3000")
        self.assertTrue(adapter.audit_rebuild(data, data, {})["ok"])
        with self.assertRaisesRegex(AdapterError, "trail"):
            adapter.parse(b"\x81\x00")
        # A more specific opcode wins only when placed earlier in recovered order.
        self.spec["rules"].insert(0, rule("special", "8140", flow={"type": "halt"}))
        self.assertEqual(self.adapter().parse(b"\x81\x40")[0].kind, "control")

    def test_signed_relative_and_big_endian_targets_and_loop_bound(self):
        self.spec["rules"].append(
            rule(
                "back",
                "55",
                [{"name": "delta", "type": "i16le", "target": {"base": "next"}}],
                {"type": "jump", "target": "delta"},
            )
        )
        adapter = self.adapter()
        data = bytes.fromhex("55fdff")
        self.assertEqual(adapter.parse(data)[0].metadata["parameters"]["delta"], -3)
        self.assertEqual(adapter.references(data)[0].target_id, "SCENE.BIN:back:0")
        self.assertTrue(control_flow(adapter, data)["complete"])
        trace = execute(adapter, data, max_steps=7)
        self.assertEqual((trace["status"], trace["steps"]), ("step_limit", 7))
        self.assertFalse(trace["ok"])
        self.spec["rules"][-1]["operands"][0] = {
            "name": "delta",
            "type": "u16be",
            "target": {"base": "file", "addend": 1},
        }
        data = bytes.fromhex("55000200")
        self.assertEqual(execute(self.adapter(), data)["status"], "halted")
        self.spec["rules"][-1]["operands"][0]["target"] = {"base": "instruction", "addend": 3}
        self.assertTrue(execute(self.adapter(), bytes.fromhex("55000000"))["ok"])

    def test_indirect_targets_remain_unresolved_in_cfg_but_can_execute_with_state(self):
        self.spec["state"]["destination"] = {"type": "int", "bits": 16, "signed": False}
        self.spec["rules"].append(rule("indirect", "55", flow={"type": "jump", "target": {"var": "destination"}}))
        adapter = self.adapter()
        graph = control_flow(adapter, b"\x55\x00")
        self.assertFalse(graph["complete"])
        self.assertTrue(any(p["kind"] == "indirect_target" for p in graph["problems"]))
        self.assertEqual(execute(adapter, b"\x55\x00")["status"], "needs_input")
        self.assertTrue(execute(adapter, b"\x55\x00", initial_state={"destination": 1})["ok"])
        self.spec["rules"][-1]["semantics"]["flow"]["target"] = 1
        self.assertTrue(control_flow(self.adapter(), b"\x55\x00")["complete"])

    def test_return_underflow_call_depth_and_missing_halt(self):
        adapter = self.adapter()
        self.assertEqual(execute(adapter, b"\x22")["status"], "stack_underflow")
        self.assertEqual(execute(adapter, bytes.fromhex("21000000"), max_call_depth=3)["status"], "call_depth_limit")
        self.assertEqual(execute(adapter, b"\x10\x01")["status"], "invalid_target")
        self.assertFalse(control_flow(adapter, b"\x10\x01")["complete"])
        self.assertEqual(execute(adapter, bytes.fromhex("210000"))["status"], "invalid_return_address")
        for kwargs in ({"max_steps": 0}, {"max_steps": True}, {"max_call_depth": 0}, {"entry": -1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(AdapterError):
                execute(adapter, self.data, **kwargs)

    def test_integer_and_boolean_expression_semantics(self):
        def calc(op, *args):
            return evaluate({"op": op, "args": list(args)}, {}, {})

        self.assertEqual(calc("div", -7, 3), -2)
        self.assertEqual(calc("mod", -7, 3), -1)
        self.assertEqual(calc("shr", -4, 1), -2)
        self.assertEqual(calc("bit_and", 7, 3), 3)
        self.assertEqual(calc("bit_or", 4, 3), 7)
        self.assertEqual(calc("bit_xor", 7, 3), 4)
        self.assertEqual(calc("bit_not", 0), -1)
        self.assertEqual(calc("neg", 3), -3)
        self.assertEqual(calc("sub", 7, 2), 5)
        self.assertEqual(calc("mul", 7, 2), 14)
        self.assertEqual(calc("shl", 7, 2), 28)
        self.assertTrue(calc("eq", "a", "a"))
        self.assertTrue(calc("not", 0))
        div_zero = {"op": "div", "args": [1, 0]}
        self.assertFalse(calc("and", False, div_zero))
        self.assertTrue(calc("or", True, div_zero))
        for op in ("and", "or"):
            result = evaluate({"op": op, "args": [{"var": "choice"}, op == "or"]}, {}, {"choice": UNKNOWN})
            self.assertEqual(result, op == "or")
        for op, args in (("div", (1, 0)), ("shl", (1, 64)), ("add", ("1", 1)), ("eq", (True, 1))):
            with self.subTest(op=op), self.assertRaises(AdapterError):
                calc(op, *args)

    def test_signed_state_wrap_and_unknown_propagation(self):
        self.spec["state"]["counter"] = {"type": "int", "bits": 8, "signed": True, "initial": 127}
        result = execute(self.adapter(), b"\x11\x01\x00")
        self.assertEqual(result["state"]["counter"], -128)
        del self.spec["state"]["counter"]["initial"]
        result = execute(self.adapter(), b"\x11\x01\x00")
        self.assertIsNone(result["state"]["counter"])
        self.assertIn("counter", result["unknown_state"])

    def test_evaluation_failure_is_a_structured_trace_failure(self):
        self.spec["rules"][1]["semantics"]["effects"][0]["value"] = {"op": "div", "args": [1, 0]}
        trace = execute(self.adapter(), self.data)
        self.assertEqual(trace["status"], "evaluation_error")
        self.assertFalse(trace["ok"])
        self.assertIn("division by zero", trace["problems"][0]["error"])

    def test_truncated_integer_string_and_invalid_codec_are_rejected(self):
        for data in (b"\x20\x01", b"\x30\x05hi", b"\x30\x01\xff"):
            with self.subTest(data=data), self.assertRaises(AdapterError):
                self.adapter().parse(data)
        self.spec["encoding"] = "no-such-codec"
        with self.assertRaisesRegex(AdapterError, "encoding"):
            self.adapter()

    def test_variable_length_text_encoding_and_no_edit_identity(self):
        adapter = self.adapter()
        data = b"\x30\x02NO\x00"
        self.assertEqual(adapter.rebuild(data, {}), data)
        rebuilt = adapter.rebuild(data, {0: "LONGER"})
        self.assertEqual(rebuilt, b"\x30\x06LONGER\x00")
        self.assertTrue(adapter.audit_rebuild(data, rebuilt, {0: "LONGER"})["ok"])
        with self.assertRaisesRegex(AdapterError, "width"):
            adapter.rebuild(data, {0: "a" * 256})

    def test_generated_adapter_accepts_compatible_runtime(self):
        output = self.root / "generated"
        build(self.path, output)
        runtime = self.root / "another-runtime"
        shutil.copytree(
            ROOT / "skills/pc98-runtime/pc98_toolkit",
            runtime / "pc98_toolkit",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        code = (
            "import sys, runpy; sys.path.insert(0, " + repr(str(runtime)) + "); "
            "import pc98_toolkit.static_adapter; runpy.run_path(" + repr(str(output / "adapter.py")) + ")"
        )
        result = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "-B", "-c", code], capture_output=True, text=True, encoding="utf-8"
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cstrings_fixed_strings_and_raw_bytes(self):
        self.spec["rules"] = [
            self.spec["rules"][0],
            rule(
                "message",
                "30",
                [
                    {"name": "tag", "type": "bytes", "length": 2},
                    {"name": "value", "type": "cstring", "terminator_hex": "00"},
                ],
                kind="text",
                text={"operand": "value"},
            ),
        ]
        adapter = self.adapter()
        data = b"\x30\xf0\xf1hi\x00\x00"
        self.assertEqual(adapter.parse(data)[0].metadata["parameters"]["tag"], "f0f1")
        rebuilt = adapter.rebuild(data, {0: "there"})
        self.assertEqual(rebuilt, b"\x30\xf0\xf1there\x00\x00")
        with self.assertRaisesRegex(AdapterError, "terminator"):
            adapter.rebuild(data, {0: "a\x00b"})
        with self.assertRaisesRegex(AdapterError, "unterminated"):
            adapter.parse(b"\x30\xf0\xf1hi")
        self.spec["rules"][-1]["operands"][-1] = {"name": "value", "type": "string", "length": 2}
        with self.assertRaisesRegex(AdapterError, "fixed string"):
            self.adapter().rebuild(b"\x30\xf0\xf1hi\x00", {0: "three"})

    def test_address_bearing_streams_require_explicit_project_relocation(self):
        adapter = self.adapter()
        same_width = adapter.rebuild(self.data, {7: "OK"})
        self.assertTrue(adapter.audit_rebuild(self.data, same_width, {7: "OK"})["ok"])
        with self.assertRaisesRegex(AdapterError, "relocation"):
            adapter.verify_rebuild(self.data, adapter.rebuild(self.data, {7: "LONG"}))
        # Equal total size still moves instruction boundaries.
        with self.assertRaisesRegex(AdapterError, "layout"):
            adapter.verify_rebuild(self.data, adapter.rebuild(self.data, {7: "Y", 12: "LONG"}))

    def test_rejects_invalid_specification_instead_of_ignoring_mistakes(self):
        changes = [
            lambda s: s.update(format="old"),
            lambda s: s.update(semantics="code"),
            lambda s: s["rules"].append(copy.deepcopy(s["rules"][0])),
            lambda s: s["rules"][0].update(name="unknown"),
            lambda s: s["rules"][0].update(evidence=[]),
            lambda s: s["rules"][0].update(evidence=["missing"]),
            lambda s: s["rules"][1]["operands"][0].update(type="u13"),
            lambda s: s["rules"][1]["operands"][0].update(length=1),
            lambda s: s["rules"][6]["operands"][1].update(length={"param": "missing"}),
            lambda s: s["rules"][1]["semantics"]["effects"][0].update(var="undeclared"),
            lambda s: s["rules"][1]["semantics"]["effects"][0].update(value={"python": "print('bad')"}),
            lambda s: s["rules"][1]["semantics"]["effects"][0].update(value={"op": "exec", "args": []}),
            lambda s: s["rules"][3]["semantics"]["flow"].update(target="missing"),
            lambda s: s["rules"][0]["semantics"]["flow"].update(target=0),
            lambda s: s["state"]["counter"].update(initial=256),
        ]
        for change in changes:
            spec = copy.deepcopy(self.spec)
            change(spec)
            with self.subTest(spec=spec), self.assertRaises(AdapterError):
                validate_spec(spec)

    def test_build_generates_runnable_pinned_adapter_and_existing_audit_integration(self):
        adapter = self.adapter()
        output = self.root / "generated 生成"
        receipt = build(self.path, output)
        for item in receipt["outputs"]:
            self.assertEqual(sha256_file(output / item["path"]), item["sha256"])
        trace_path = self.root / "trace.json"
        self.cli(
            "run",
            "--input",
            self.model / "SCENE.BIN",
            "--state",
            self.model / "true-state.json",
            "--output",
            trace_path,
            script=output / "adapter.py",
        )
        self.assertEqual(read_json(trace_path)["state"]["counter"], 6)
        master = text_manifest.create(decode(adapter, self.data, "SCENE.BIN"), self.model)
        master_path = self.root / "master.json"
        atomic_json(master_path, master)
        report = audit_ops.audit(master_path, self.model, self.model, output / "op-profile.json")
        self.assertTrue(report["ok"], report)
        report_path = self.root / "audit.json"
        atomic_json(report_path, report)
        self.assertTrue(audit_ops.validate_report(report_path, master)["ok"])
        (self.model / "evidence.md").write_text("Changed evidence", encoding="utf-8")
        self.assertFalse(audit_ops.validate_report(report_path, master)["ok"])
        failed = self.cli(
            "run", "--input", self.model / "SCENE.BIN", "--output", trace_path, script=output / "adapter.py", expected=2
        )
        self.assertIn("evidence fingerprint", failed.stderr)

    def test_generated_profile_audits_restored_translation_bytes(self):
        original = b"\x30\x06" + b"A{n}BC" + b"\x00"
        (self.model / "SCENE.BIN").write_bytes(original)
        adapter = self.adapter()
        master = text_manifest.create(decode(adapter, original, "SCENE.BIN"), self.model)
        _, row = next(text_manifest.text_records(master))
        structure = split_text(row["original_text"], record_id=row["id"])
        self.assertEqual(structure["plain_text"], "ABC")
        restored = restore_text(structure, "XY")["text"]
        self.assertEqual(restored, "X{n}Y")
        row["translation_final"] = restored
        manifest = self.root / "master.json"
        atomic_json(manifest, master)
        output = self.root / "generated"
        build(self.path, output)
        streams = self.root / "rebuilt"
        streams.mkdir()
        candidate = streams / "SCENE.BIN"
        candidate.write_bytes(adapter.rebuild(original, {row["offset"]: restored}))
        args = (manifest, self.model, streams, output / "op-profile.json")
        self.assertTrue(audit_ops.audit(*args)["ok"])
        candidate.write_bytes(adapter.rebuild(original, {row["offset"]: "XY"}))
        self.assertFalse(audit_ops.audit(*args)["ok"])

    def test_repeat_build_and_reject_stale_evidence_or_duplicate_json(self):
        self.adapter()
        build(self.path, self.root / "generated")
        build(self.path, self.root / "generated")
        with self.assertRaisesRegex(ValueError, "overlaps"):
            build(self.path, self.model)
        self.assertEqual(list(self.root.glob(".pc98-interpreter-*")), [])
        (self.model / "evidence.md").write_text("different", encoding="utf-8")
        with self.assertRaisesRegex(AdapterError, "fingerprint"):
            load_spec(self.path)
        self.path.write_text('{"format":"one","format":"two"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            load_spec(self.path)

    def test_cli_decode_cfg_run_and_input_overwrite_protection(self):
        self.adapter()
        for command in ("decode", "cfg", "run"):
            output = self.root / (command + ".json")
            result = self.cli(
                command,
                "--spec",
                self.path,
                "--input",
                self.model / "SCENE.BIN",
                "--output",
                output,
                expected=1 if command == "run" else 0,
            )
            self.assertEqual(json.loads(result.stdout)["ok"], command != "run")
            report = read_json(output)
            roles = {item["role"] for item in report["inputs"]}
            self.assertTrue({"op_spec", "op_evidence", "consumer_stream"} == roles)
        original = self.path.read_bytes()
        self.cli("decode", "--spec", self.path, "--input", self.model / "SCENE.BIN", "--output", self.path, expected=2)
        self.assertEqual(self.path.read_bytes(), original)

    def test_configured_spec_supports_offline_execution_and_cli_override(self):
        config = self.root / "config.json"
        atomic_json(
            config,
            {
                "format": options.CONFIG_FORMAT,
                "skill": "build-pc98-text-toolchain",
                "options": {"allow_runtime_checks": False},
                "context": {"op_spec": str(self.path)},
            },
        )
        trace = self.root / "trace.json"
        self.cli(
            "run",
            "--input",
            self.model / "SCENE.BIN",
            "--state",
            self.model / "true-state.json",
            "--output",
            trace,
            "--config",
            config,
        )
        self.assertEqual(read_json(trace)["state"]["counter"], 6)
        self.cli("build", "--out-dir", self.root / "generated", "--config", config)
        self.cli(
            "build",
            "--out-dir",
            self.root / "invalid",
            "--config",
            config,
            "--spec",
            self.model / "true-state.json",
            expected=2,
        )
        self.assertFalse((self.root / "invalid").exists())


if __name__ == "__main__":
    unittest.main()
