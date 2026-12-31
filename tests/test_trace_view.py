# SPDX-License-Identifier: GPL-2.0-only
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

from test_relocation import DATA, SPEC, SpecAdapter, execute, load_spec, main

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.routes import explore
from pc98_toolkit.static_op_spec import validate_spec


class TraceViews(unittest.TestCase):
    def test_single_run_address_masks_strings_without_touching_vm(self):
        spec = load_spec(SPEC)
        spec.data["state"]["text_var"] = {"type": "str"}
        secret = "HIDDEN"
        msg = next(rule for rule in spec.data["rules"] if rule["name"] == "message")
        msg["semantics"]["effects"] = [
            {"type": "set", "var": "text_var", "value": {"param": "value"}},
            {"type": "emit", "kind": "text", "name": "extra", "parameters": {"caption": {"var": "text_var"}}},
        ]
        adapter = SpecAdapter(replace(spec, data=validate_spec(spec.data)), "scene")
        state = {"choice": True, "text_var": secret}
        view = execute(adapter, DATA, initial_state=state, text_mode="address")
        self.assertTrue(view["ok"])
        self.assertEqual(view["events"][3]["display_text"], "scene@0xC")
        self.assertNotIn("text", view["events"][3])
        self.assertNotIn("opcode_hex", view["events"][3])
        self.assertNotIn("YES", json.dumps(view))
        self.assertNotIn(secret, json.dumps(view))
        full = execute(adapter, DATA, initial_state=state)
        self.assertEqual(full["state"]["text_var"], "YES")
        self.assertEqual(full["events"][4]["parameters"]["caption"], "YES")
        self.assertEqual(full, execute(adapter, DATA, initial_state=state, text_mode="original"))
        self.assertNotIn("text_mode", full)
        report = explore(adapter, DATA, {"text_var": [secret]}, text_mode="placeholder")
        self.assertNotIn(secret, json.dumps(report))
        self.assertNotIn("YES", json.dumps(report))
        self.assertEqual(state["text_var"], secret)
        with self.assertRaises(AdapterError):
            execute(adapter, DATA, text_mode="omit")
        with self.assertRaises(AdapterError):
            explore(adapter, DATA, {}, text_mode="omit")

    def test_invalid_string_target_not_copied(self):
        spec = load_spec(SPEC)
        spec.data["state"]["dest"] = {"type": "str", "initial": "HIDDEN"}
        branch = next(rule for rule in spec.data["rules"] if rule["name"] == "branch")
        branch["semantics"]["flow"]["target"] = {"var": "dest"}
        a = SpecAdapter(replace(spec, data=validate_spec(spec.data)))
        trace = execute(a, DATA, initial_state={"choice": True}, text_mode="placeholder")
        self.assertEqual(trace["status"], "invalid_target")
        self.assertNotIn("HIDDEN", json.dumps(trace))

    def test_route_view_checks_real_text_before_projection(self):
        profile = {
            "initial": "w",
            "windows": {"w": {"width": 16, "height": 16}},
            "samples": {"name": ["HIDDEN"]},
            "controls": {"set_counter": "noop", "add_counter": "noop", "halt": "noop", "wait": "wait"},
        }
        a = SpecAdapter(load_spec(SPEC))
        actual = explore(a, DATA, {}, layout=profile)
        for mode, value in (("placeholder", "<text>"), ("address", "stream@0xC")):
            redacted = explore(a, DATA, {}, layout=profile, text_mode=mode)
            self.assertEqual(actual["ok"], redacted["ok"])
            self.assertEqual(actual["observed_graph"], redacted["observed_graph"])
            self.assertEqual([r["ok"] for r in redacted["routes"]], [True, False])
            route = redacted["routes"][1]
            self.assertEqual(route["events"][3]["display_text"], value)
            self.assertNotIn("YES", json.dumps(redacted))
            self.assertNotIn("HIDDEN", json.dumps(redacted))
            self.assertNotIn("char", route["layout"]["problems"][0])
            self.assertNotIn("screens", route["layout"])
            self.assertEqual(route["layout"]["screen_count"], 1)
        self.assertEqual(actual["routes"][1]["layout"]["problems"][0]["char"], "S")

    def test_cli_and_plan_precedence(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            dst = Path(tmp) / "trace.json"
            plan = dst.with_name("plan.json")
            args = ["--spec", str(SPEC), "--input", str(SPEC.with_name("SCENE.BIN")), "--output", str(dst)]
            self.assertEqual(
                main(["run", *args, "--state", str(SPEC.with_name("false-state.json")), "--text-mode", "placeholder"]),
                0,
            )
            self.assertEqual(json.loads(dst.read_bytes())["events"][3]["display_text"], "<text>")
            plan.write_text('{"text_mode":"address"}')
            cmd = ["explore", *args, "--plan", str(plan)]
            self.assertEqual(main(cmd), 0)
            self.assertEqual(json.loads(dst.read_bytes())["text_mode"], "address")
            self.assertEqual(main([*cmd, "--text-mode", "original"]), 0)
            self.assertNotIn("text_mode", json.loads(dst.read_bytes()))
