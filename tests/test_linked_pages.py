# SPDX-License-Identifier: GPL-2.0-only
"""A valid address on the wrong page must never count as a successful build."""

import json
import tempfile
import unittest
from pathlib import Path

from test_relocation import DATA, SPEC, SpecAdapter, execute, load_spec

from pc98_toolkit.address_fields import Pointer, migrate_table
from pc98_toolkit.errors import AdapterError, ToolkitError
from pc98_toolkit.relocation import relocate, relocate_pages
from pc98_toolkit.static_interpreter import main

LINK = {"stream:call:0": "sub"}
SUB = DATA[7:11] + bytes(19) + bytes.fromhex("110822")


class LinkedPages(unittest.TestCase):
    def setUp(self):
        self.adapter = SpecAdapter(load_spec(SPEC))

    def test_external_pointers_follow_callee_only(self):
        pages = {"stream": DATA, "sub": SUB}
        for edits, expected in [
            ({}, 23),
            ({"stream:message:0": "LONG"}, 23),
            ({"sub:message:0": "LONG"}, 25),
            ({"stream:message:0": "LONGER", "sub:message:0": "Y"}, 22),
        ]:
            output, reports = relocate_pages(self.adapter, pages, edits, LINK)
            self.assertEqual(output["stream"][-8], expected)
            self.assertEqual(reports["stream"]["links"][0]["target_id"], "sub:add_counter:0")
            self.assertTrue(all(report["audit"]["ok"] for report in reports.values()))
            for choice in (True, False):
                runs = [
                    execute(
                        self.adapter,
                        files["stream"],
                        initial_state={"choice": choice},
                        pages={"sub": files["sub"]},
                        links=LINK,
                    )
                    for files in (pages, output)
                ]
                self.assertEqual(runs[1]["state"]["counter"], 9 if choice else 1)
                for key in ("state", "call_stack", "return_streams", "complete"):
                    self.assertEqual(runs[0][key], runs[1][key])
                self.assertEqual(*[[(e["stream"], e["name"]) for e in run["events"]] for run in runs])

    def test_page_identity_and_boundaries(self):
        caller = DATA[:18] + b"\x1e" + DATA[19:]
        output, _ = relocate_pages(self.adapter, {"stream": caller, "sub": bytes(30) + b"\x22"}, {}, LINK)
        self.assertEqual(output["stream"], caller)
        for link, page in [
            (LINK, SUB[:23]),
            (LINK, SUB[:22] + b"\x11\x00"),
            ({"stream:halt:0": "sub"}, SUB),
            ({"stream:call:0": "other"}, SUB),
            ({"unknown": "sub"}, SUB),
        ]:
            with self.assertRaises(AdapterError):
                relocate_pages(self.adapter, {"stream": DATA, "sub": page}, {}, link)
        with self.assertRaisesRegex(ValueError, "mapping"):
            relocate_pages(self.adapter, {"stream": DATA}, {"absent": "a"}, {})
        with self.assertRaisesRegex(ValueError, "page"):
            relocate(self.adapter.derive(external_links=LINK), DATA, {})
        with self.assertRaisesRegex(ValueError, "page"):
            relocate_pages(self.adapter, {"stream": DATA, "STREAM": DATA}, {}, {})

    def test_unsorted_table_and_overlap(self):
        self.assertEqual(migrate_table(b"\1\2", [Pointer(1, 1), Pointer(0, 1)], {1: 2, 2: 3}), b"\2\3")
        with self.assertRaises(ToolkitError):
            migrate_table(b"\1\2", [Pointer(1, 1), Pointer(0, 2)], {2: 3, 513: 54})

    def test_cli_graph_and_run(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "stream").write_bytes(DATA)
            (root / "sub").write_bytes(SUB)
            (root / "plan").write_text(json.dumps({"pages": {"sub": "sub"}, "links": LINK}))
            (root / "state").write_text('{"choice":true}')
            args = [
                "--input",
                str(root / "stream"),
                "--spec",
                str(SPEC),
                "--plan",
                str(root / "plan"),
                "--output",
                str(root / "out"),
            ]
            self.assertEqual(main(["cfg", *args]), 0)
            graph = json.loads((root / "out").read_bytes())
            self.assertIn({"stream": "sub", "offset": 23}, graph["reachable_offsets"])
            self.assertTrue(
                any(
                    e["kind"] == "possible_return"
                    and e["stream"] == "sub"
                    and e["to_stream"] == "stream"
                    and e["to"] == 20
                    for e in graph["edges"]
                )
            )
            self.assertEqual(main(["run", *args, "--state", str(root / "state")]), 0)
            self.assertEqual(json.loads((root / "out").read_bytes())["state"]["counter"], 9)
            (root / "sub").write_bytes(SUB[:23])
            self.assertEqual(main(["cfg", *args]), 1)
            (root / "plan").write_text('{"domains":{}}')
            with self.assertRaises(SystemExit):
                main(["run", *args])

    def test_indirect_call_can_execute_but_cannot_be_statically_patched(self):
        self.adapter.rules["call"]["semantics"]["flow"]["target"] = {"param": "address"}
        self.assertTrue(
            execute(self.adapter, DATA, pages={"sub": SUB}, links=LINK, initial_state={"choice": True})["ok"]
        )
        with self.assertRaisesRegex(ValueError, "indirect"):
            relocate_pages(self.adapter, {"stream": DATA, "sub": SUB}, {}, LINK)

    def test_mixed_readback_refuses_an_unexpected_span(self):
        from test_spec_text import make_spec, message

        label = message()
        label["operands"].insert(0, {"name": "dest", "type": "u8", "target": {"base": "file"}})
        adapter = SpecAdapter(make_spec(label), direct_relocation=True)
        original = bytes.fromhex("3000415c")
        audit = adapter.audit_rebuild(original, original, {0: "AB"})
        self.assertFalse(audit["checks"]["encoded_text"])
