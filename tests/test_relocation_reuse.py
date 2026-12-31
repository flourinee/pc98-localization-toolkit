# SPDX-License-Identifier: GPL-2.0-only
"""Keep final and no-edit readback independent when reusing source tokens."""

import unittest
from unittest.mock import patch

from test_relocation import DATA, SPEC, SpecAdapter, load_spec, relocate

from pc98_toolkit.relocation import relocate_by_id


class SourceReuse(unittest.TestCase):
    def test_known_source_is_decoded_once_plus_no_edit_readback(self):
        adapter = SpecAdapter(load_spec(SPEC), "page")
        expected = relocate(adapter, DATA, {7: "LONG"})
        decoded = []
        parse = SpecAdapter.parse

        def counted(self, data):
            decoded.append(data)
            return parse(self, data)

        with patch.object(SpecAdapter, "parse", counted):
            actual = relocate_by_id(adapter, DATA, {"page:message:0": "LONG"})
        self.assertEqual(actual, expected)
        # Original, preliminary, final, independently read final, no-edit round trip.
        self.assertEqual(len(decoded), 5)
        self.assertEqual(decoded.count(DATA), 2)
        self.assertEqual(decoded.count(expected[0]), 2)
        self.assertNotEqual(decoded[1], expected[0])
        self.assertTrue(all(actual[1]["audit"]["checks"].values()))

    def test_reject_wrong_stream_or_control_or_missing_content(self):
        adapter = SpecAdapter(load_spec(SPEC), "page")
        for changes in ({"other:message:0": "abc"}, {"page:branch:0": "abc"}, {"page:message:0": ""}):
            with self.assertRaisesRegex(ValueError, "mapping"):
                relocate_by_id(adapter, DATA, changes)
        self.assertEqual(relocate_by_id(adapter, DATA, {})[0], DATA)
