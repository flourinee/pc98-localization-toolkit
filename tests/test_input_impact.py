# SPDX-License-Identifier: GPL-2.0-only
import unittest

from test_relocation import DATA, SPEC, SpecAdapter, load_spec

from pc98_toolkit.relocation import inspect_baseline, relocate_by_id


class InputImpact(unittest.TestCase):
    def test_compare_changed_records_and_offsets_independently(self):
        adapter = SpecAdapter(load_spec(SPEC), "s")
        a, b = "s:message:0", "s:message:1"
        stream, report = relocate_by_id(adapter, DATA, {a: "LONG"})
        self.assertEqual(inspect_baseline(adapter, DATA, {a: "LONG"}, stream), (report, [], [], 28))
        self.assertEqual(inspect_baseline(adapter, DATA, {a: "LONG", b: "YES"}, stream), (report, [], [], 28))
        self.assertEqual(inspect_baseline(adapter, DATA, {}, stream)[1], [a])
        self.assertEqual(inspect_baseline(adapter, DATA, {a: "MORE"}, stream), (report, [a], [], 28))
        prior, changed, moved, size = inspect_baseline(adapter, DATA, {a: "Y", b: "LONG"}, DATA)
        self.assertEqual(size, len(DATA))
        self.assertEqual(prior["output_sha256"], prior["source_sha256"])
        self.assertEqual(changed, [a, b])
        self.assertIn("s:halt:0", moved)
        self.assertNotIn("s:call:0", moved)
        with self.assertRaisesRegex(ValueError, "non-address"):
            inspect_baseline(adapter, DATA, {a: "LONG"}, stream[:1] + b"\x54" + stream[2:])
