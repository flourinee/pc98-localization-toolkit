# SPDX-License-Identifier: GPL-2.0-only
"""Lock the 0.4.0 synthetic report identities while checking exact per-stream decode counts."""

import unittest
from collections import Counter
from unittest.mock import patch

from test_relocation import DATA, SPEC, SpecAdapter, load_spec

from pc98_toolkit.io import digest, json_bytes
from pc98_toolkit.routes import explore
from pc98_toolkit.static_vm import _prepare


class DecodeReuse(unittest.TestCase):
    def test_256_inputs_and_cross_page_report_bytes(self):
        adapter = SpecAdapter(load_spec(SPEC))
        parsed: Counter[str] = Counter()
        original = SpecAdapter.parse

        def count(self, data):
            parsed[self.stream_id] += 1
            return original(self, data)

        with patch.object(SpecAdapter, "parse", count):
            result = explore(adapter, DATA, {"choice": [True, False], "counter": list(range(128))})
            self.assertEqual(parsed, {"stream": 1})
            self.assertEqual(result["cases"], 256)
            self.assertEqual(result["observed_graph"]["visits"], 1792)
            self.assertEqual(
                digest(json_bytes(result)), "3f786871930e763ca9495fcb2081e5a0cec6b5c6cedb846c304c46b9b0c589d5"
            )
            parsed.clear()
            result = explore(
                adapter,
                DATA,
                {"choice": [True, False], "counter": list(range(4))},
                pages={"sub": DATA},
                links={"stream:call:0": "sub"},
            )
            self.assertEqual(parsed, {"stream": 1, "sub": 1})
            self.assertEqual(
                digest(json_bytes(result)), "15ba4a6572a896391d04d7476297a07676b35cb05d3337f3985569d258cd3adf"
            )

    def test_no_shared_mutable_event_data(self):
        adapter = SpecAdapter(load_spec(SPEC))
        prepared = _prepare(adapter, DATA, {}, {})
        with self.assertRaises(TypeError):
            prepared.streams["stream"][0].metadata["parameters"]["bad"] = True
        result = explore(adapter, DATA, {"choice": [True], "counter": [0, 1]})
        first, second = result["routes"]
        first["events"][0]["parameters"]["new"] = 1
        first["constraints"][0]["condition"]["corrupt"] = 1
        self.assertNotIn("new", second["events"][0]["parameters"])
        self.assertEqual(second["constraints"][0]["condition"], {"var": "choice"})
        self.assertNotIn("corrupt", adapter.rules["branch"]["semantics"]["flow"]["condition"])
        changed = adapter.rebuild(DATA, {7: "up"})
        rerun = explore(adapter, changed, {"choice": [False]})
        self.assertEqual(rerun["routes"][0]["events"][3]["text"], "up")

    def test_enumeration_order_is_independent(self):
        adapter = SpecAdapter(load_spec(SPEC))

        def normalized(values):
            report = explore(adapter, DATA, {"counter": values, "choice": [False, True]})
            return {
                tuple(case["initial"].items()): [
                    (e["file_offset"], e["state_after"], e.get("return_stack")) for e in case["events"]
                ]
                for case in report["routes"]
            }

        self.assertEqual(normalized([0, 1, 255]), normalized([255, 1, 0]))
