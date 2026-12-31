# SPDX-License-Identifier: GPL-2.0-only
"""Malformed backends, VM transitions and bounded CLI execution."""

import json
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from unittest.mock import patch

from helpers import ROOT, RuntimeCase

from pc98_toolkit import static_interpreter as cli
from pc98_toolkit import static_op_spec as op
from pc98_toolkit import static_vm as vm
from pc98_toolkit.engine_adapter import AdapterError, DemoAdapter, Reference, StructuralFixup, Token, self_test
from pc98_toolkit.static_adapter import SpecAdapter


class AdapterEdges(RuntimeCase):
    def test_decoder_progress_and_boundaries(self):
        adapter = DemoAdapter()
        for bad, message in (
            (Token("control", 0, 0, b""), "progress"),
            (Token("control", 0, 1, b"xx"), "length"),
            (Token("control", 0, 1, b"y"), "bytes"),
            (Token("control", 1, 1, b"x"), "coverage gap"),
        ):
            with patch.object(adapter, "decode_next", return_value=bad), self.assertRaisesRegex(AdapterError, message):
                adapter.parse(b"x")

        # A third-party token can supply its own validator. The final stream bound must still hold.
        class CustomToken(Token):
            def validate(self, source):
                if self.raw != source:
                    raise ValueError("bad signature")

        with patch.object(adapter, "decode_next", return_value=CustomToken("control", 0, 2, b"x")):
            with self.assertRaisesRegex(AdapterError, "parser ended"):
                adapter.parse(b"x")
            with self.assertRaisesRegex(ValueError, "bad signature"):
                adapter.parse(b"z")
        self.assertEqual(adapter.control_signature(b"A\0"), [("control", "end", b"\0")])
        with self.assertRaisesRegex(AdapterError, "no-edit"):
            adapter.verify_rebuild(b"A", b"B", no_edit=True)

    def test_consumers_cannot_redefine_controls(self):
        adapter = DemoAdapter()
        control = Token("control", 0, 1, b"\0", "end", metadata={"id": "c1", "opcode": "end"})
        for after, error in (
            (replace(control, name="skip"), "kind/order"),
            (replace(control, metadata={"id": "other"}), "identity"),
            (replace(control, metadata={"id": "c1"}), "opcode"),
            (replace(control, metadata={**control.metadata, "wait": 3}), "semantics"),
        ):
            with self.assertRaisesRegex(AdapterError, error):
                adapter.verify_rebuild(b"\0", b"\0", source_tokens=[control], target_tokens=[after])
        unknown = replace(control, kind="unknown")
        with self.assertRaisesRegex(AdapterError, "unknown"):
            adapter.verify_rebuild(b"\0", b"x", source_tokens=[unknown], target_tokens=[replace(unknown, raw=b"x")])
        with self.assertRaisesRegex(AdapterError, "incomplete"):
            adapter.verify_rebuild(b"x", b"x", fixups=(StructuralFixup("", b"a", b"b", "why"),))
        ref = Reference("source", "address", "c1")
        for refs, message in (([ref, ref], "duplicate"), ([replace(ref, field="")], "incomplete")):
            with patch.object(adapter, "references", return_value=refs), self.assertRaisesRegex(AdapterError, message):
                adapter.verify_rebuild(b"\0", b"\0", source_tokens=[control], target_tokens=[control])

    def test_rebuild_reports_the_failed_check(self):
        adapter = DemoAdapter()
        with patch.object(adapter, "decode_next", side_effect=AdapterError("bad")):
            result = adapter.audit_rebuild(b"s", b"s", {})
            self.assertEqual(result["problems"], [{"check": "parse", "error": "bad"}])
        with patch.object(adapter, "encode_text", return_value=b""):
            result = adapter.audit_rebuild(b"s", b"s", {0: "x"})
            self.assertIn("nonempty", result["problems"][0]["error"])
        self.assertFalse(adapter.audit_rebuild(b"s", b"s", {1: "x"})["ok"])
        self.assertFalse(adapter.audit_rebuild(b"\0", b"x", {})["ok"])
        with patch.object(adapter, "encode_text", return_value=b"a"):
            report = adapter.audit_rebuild(b"a", b"a", {0: "b"})
            self.assertIn("decodes differently", report["problems"][0]["error"])
        report = adapter.audit_rebuild(b"ab", b"ac", {0: "a"})
        self.assertFalse(report["checks"]["encoded_text"])

    def test_legacy_override_and_selftest(self):
        class CustomVerifier(DemoAdapter):
            def verify_rebuild(
                self, original, rebuilt, *, no_edit=False, fixups=(), source_tokens=None, target_tokens=None
            ):
                super().verify_rebuild(
                    original,
                    rebuilt,
                    no_edit=no_edit,
                    fixups=fixups,
                    source_tokens=source_tokens,
                    target_tokens=target_tokens,
                )

        self.assertTrue(CustomVerifier().audit_rebuild(b"abc", b"abc", {})["ok"])
        with patch.object(DemoAdapter, "encode_text", lambda self, text, token: text.encode()):
            with self.assertRaisesRegex(AssertionError, "collision"):
                self_test()
        self.assertIn("self_test=ok", self.cli("engine_adapter", "self-test"))


class StaticExecution(RuntimeCase):
    def setUp(self):
        super().setUp()
        self.folder = ROOT / "examples/static-interpreter"
        self.path = self.folder / "op-spec.json"
        self.scene = self.folder / "SCENE.BIN"
        self.spec = op.load_spec(self.path)

    def test_invalid_path_and_stale_inputs(self):
        with patch("os.path.relpath", side_effect=ValueError):
            self.assertEqual(cli.relative(self.scene, self.root), str(self.scene.resolve()))
        with self.assertRaisesRegex(AdapterError, "changed"):
            cli.build(self.path, self.root, expected_sha256="stale")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.main(
                ["decode", "--input", str(self.scene), "--output", str(self.root / "a")],
                default_spec=self.path,
                expected_spec_sha256="stale",
            )

    def test_cli_paths(self):
        self.cli("static_interpreter", "build", "--spec", self.path, "--out-dir", self.root / "built")
        dst = self.root / "report.json"
        args = ["--spec", self.path, "--input", self.scene, "--output", dst]
        for command in ("decode", "cfg", "run"):
            extra = ["--state", self.folder / "true-state.json"] if command == "run" else []
            self.cli("static_interpreter", command, *args, *extra)
            self.assertTrue(json.loads(dst.read_text("utf-8"))["ok"])
        self.cli("static_interpreter", "run", *args, expected=1)
        self.cli("static_interpreter", "cfg", *args, "--file-name", "../file", expected=2)
        with redirect_stdout(StringIO()):
            self.assertEqual(
                0, cli.main(["decode", *map(str, args)], expected_spec_sha256=self.spec.inputs[0]["sha256"])
            )

    def test_byte_range_and_invalid_effect(self):
        self.spec.data["rules"].append(
            dict(
                name="letters",
                kind="text",
                match={"ranges": [[65, 90]]},
                text={"length": 1},
                operands=[],
                evidence=["fixture"],
                semantics={"effects": [], "flow": {"type": "next"}},
            )
        )
        adapter = SpecAdapter(replace(self.spec, data=op.validate_spec(self.spec.data)))
        self.assertEqual(adapter.rebuild(b"A", {0: "B"}), b"B")
        self.assertEqual(adapter.references(b"\xff"), [])
        self.spec.data["rules"][0]["semantics"]["effects"] = [{"type": "corrupt"}]
        with self.assertRaisesRegex(AdapterError, "unsupported effect"):
            op.validate_spec(self.spec.data)

    def test_unresolved_edges_and_unknown_state(self):
        op.expression(True, set(), set())
        self.assertTrue(vm.evaluate({"op": "and", "args": [True, True]}, {}, {}))
        self.assertIs(vm.evaluate({"op": "or", "args": [False, {"var": "x"}]}, {}, {"x": vm.UNKNOWN}), vm.UNKNOWN)
        semantics = self.spec.data["rules"][0]["semantics"]
        for flow, expect in (
            ({"type": "return"}, "unresolved_return"),
            ({"type": "unresolved", "reason": "unrecovered"}, "unresolved_semantics"),
            ({"type": "jump", "target": {"op": "div", "args": [1, 0]}}, "target_evaluation"),
        ):
            semantics["flow"] = flow
            adapter = SpecAdapter(replace(self.spec, data=op.validate_spec(self.spec.data)))
            graph = vm.control_flow(adapter, b"\0", entry=1)
            self.assertEqual([p["kind"] for p in graph["problems"]], [expect, "invalid_entry"])
            self.assertEqual(vm.execute(adapter, b"\0", entry=1)["status"], "invalid_target")
