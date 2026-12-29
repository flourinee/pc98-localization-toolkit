# SPDX-License-Identifier: GPL-2.0-only
"""A valid address on the wrong page must never count as a successful build."""

import unittest
from test_relocation import DATA, SPEC, SpecAdapter, execute, load_spec
from pc98_toolkit.relocation import relocate_pages, relocate
from pc98_toolkit.address_fields import Pointer, migrate_table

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
            with self.assertRaises(ValueError):
                relocate_pages(self.adapter, {"stream": DATA, "sub": page}, {}, link)
        with self.assertRaisesRegex(ValueError, "mapping"):
            relocate_pages(self.adapter, {"stream": DATA}, {"absent": "a"}, {})
        with self.assertRaisesRegex(ValueError, "page"):
            relocate(self.adapter.derive(external_links=LINK), DATA, {})
        with self.assertRaisesRegex(ValueError, "page"):
            relocate_pages(self.adapter, {"stream": DATA, "STREAM": DATA}, {}, {})

    def test_unsorted_table_and_overlap(self):
        self.assertEqual(migrate_table(b"\1\2", [Pointer(1, 1), Pointer(0, 1)], {1: 2, 2: 3}), b"\2\3")
        with self.assertRaises(ValueError):
            migrate_table(b"\1\2", [Pointer(1, 1), Pointer(0, 2)], {2: 3, 513: 54})
