# SPDX-License-Identifier: GPL-2.0-only
import json
import tempfile
import unittest
from pathlib import Path

from test_relocation import DATA, SPEC, SpecAdapter, load_spec, main

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.routes import explore, rpn
from pc98_toolkit.static_vm import evaluate


class Routes(unittest.TestCase):
    def test_cases(self):
        a = SpecAdapter(load_spec(SPEC))
        records = explore(a, DATA, {"counter": [3, 4]})
        self.assertEqual(records["cases"], 4)
        self.assertEqual(len(records["paths"]), 2)
        self.assertEqual(records["unobserved"], [])
        self.assertFalse(records["witnesses"]["stream:message:0"]["initial"]["choice"])
        short = explore(a, DATA, {"choice": [True, False]}, max_steps=2)
        self.assertFalse(short["ok"])
        self.assertTrue(short["unobserved"])
        for bad in ([], list(range(257))):
            with self.assertRaises(AdapterError):
                explore(a, DATA, {"counter": bad})

    def test_plan(self):
        with tempfile.TemporaryDirectory() as d:
            plan = Path(d) / "plan.json"
            out = plan.with_name("report.json")
            config = {
                "initial": "w",
                "windows": {"w": {"width": 16, "height": 16}},
                "controls": {"set_counter": "noop", "add_counter": "noop", "halt": "noop", "wait": "wait"},
            }
            plan.write_text(
                json.dumps(
                    {
                        "pages": {"B": str(SPEC.with_name("SCENE.BIN"))},
                        "links": {"SCENE.BIN:call:0": "B"},
                        "layout": config,
                    }
                )
            )
            args = [
                "explore",
                "--spec",
                str(SPEC),
                "--plan",
                str(plan),
                "--input",
                str(SPEC.with_name("SCENE.BIN")),
                "--output",
                str(out),
            ]
            self.assertEqual(main(args), 1)
            result = json.loads(out.read_bytes())
            self.assertTrue(result["routes"][0]["ok"])
            self.assertEqual(result["routes"][1]["layout"]["problems"][0]["char"], "S")
            self.assertEqual(len(result["inputs"]), 5)

    def test_expressions(self):
        e = rpn([{"param": "amount"}, {"var": "credit"}, {"op": "sub"}, 2, {"op": "mul"}], {"amount"}, {"credit"})
        self.assertEqual(evaluate(e, {"amount": 12}, {"credit": 9}), 6)
        for args in ([], [2, 3], [{"op": "neg"}], [{"op": "bad"}], [{"var": "typo"}]):
            with self.assertRaises(AdapterError):
                rpn(args, set(), set())
