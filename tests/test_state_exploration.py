# SPDX-License-Identifier: GPL-2.0-only
"""Finite witnesses preserve real branch reads, unknowns and return contexts."""

import unittest
from dataclasses import replace
from typing import Any

from test_relocation import DATA, SPEC, SpecAdapter, execute, load_spec

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.routes import explore, rpn
from pc98_toolkit.static_op_spec import expression, validate_spec
from pc98_toolkit.static_vm import UNKNOWN, evaluate


class StateExploration(unittest.TestCase):
    def test_immutable_table_checks_and_symbolic_unknown(self):
        lookup = {"table": [1, 3, 5], "index": {"var": "n"}}
        self.assertEqual(evaluate(rpn([lookup, 2, {"op": "add"}], set(), {"n"}), {}, {"n": 2}), 7)
        self.assertIs(evaluate(lookup, {}, {"n": UNKNOWN}), UNKNOWN)
        wrong: list[Any]
        for wrong in ([], [1, True], [{}], [0] * 4097, [2**64]):
            with self.assertRaises(AdapterError):
                expression({"table": wrong, "index": 0}, set(), set())
        for index in (-1, True, 3, "1"):
            with self.assertRaisesRegex(ValueError, "lookup index"):
                evaluate(lookup, {}, {"n": index})

    def test_converged_paths_and_safe_prefix(self):
        spec = load_spec(SPEC)
        adapter = SpecAdapter(spec)
        report = explore(adapter, DATA, {"counter": [1, 2]})
        graph = report["observed_graph"]
        self.assertEqual(graph["visits"], sum(node["visits"] for node in graph["nodes"]))
        self.assertTrue(graph["merged_visits"])
        self.assertTrue(graph["edges"])
        self.assertEqual(
            report["observed_order"][:3], ["stream:set_counter:0", "stream:add_counter:0", "stream:branch:0"]
        )
        self.assertEqual(report["variable_access"]["stream:set_counter:0"], {"writes": ["counter"], "reads": []})
        self.assertEqual(
            report["variable_access"]["stream:add_counter:0"], {"writes": ["counter"], "reads": ["counter"]}
        )
        witness = report["witnesses"]["stream:message:1"]
        self.assertEqual(witness["constraint_count"], 1)
        (branch,) = report["routes"][witness["route"]]["constraints"]
        self.assertTrue(branch["taken"])
        self.assertEqual(branch["state"]["choice"], True)
        self.assertNotIn("node", execute(adapter, DATA)["events"][0])
        self.assertNotIn("reads", execute(adapter, DATA)["events"][0])

    def test_branch_reads_follow_evaluation_order(self):
        spec = load_spec(SPEC)
        predicate = {"op": "or", "args": [{"var": "choice"}, {"table": [True, False], "index": {"var": "elapsed"}}]}
        branch = next(r for r in spec.data["rules"] if r["name"] == "branch")
        branch["semantics"]["flow"]["condition"] = predicate
        a = SpecAdapter(replace(spec, data=validate_spec(spec.data)))
        report = explore(a, DATA, {"choice": [True, False], "elapsed": [0, 2]})
        self.assertEqual(
            [r["events"][2]["reads"] for r in report["routes"]],
            [["choice"], ["choice"], ["choice", "elapsed"], ["choice", "elapsed"]],
        )
        self.assertEqual(report["routes"][-1]["status"], "evaluation_error")
        self.assertEqual(report["routes"][-1]["constraints"], [])

    def test_shared_return_routine_is_not_a_single_node(self):
        # Same segment and entry variables, one return opcode, two different continuations.
        data = bytes.fromhex("21 07 00 21 07 00 00 22")
        a = SpecAdapter(load_spec(SPEC))
        result = explore(a, data, {"choice": [False]})
        events = result["routes"][0]["events"]
        calls = [e for e in events if e["kind"] == "return"]
        self.assertEqual(len(calls), 2)
        self.assertNotEqual(calls[0]["node"], calls[1]["node"])
        self.assertEqual(calls[0]["state_before"], calls[1]["state_before"])
