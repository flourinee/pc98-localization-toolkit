# SPDX-License-Identifier: GPL-2.0-only
import unittest
from typing import Any

from test_relocation import DATA, SPEC, SpecAdapter, load_spec

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.guides import guide, speakers
from pc98_toolkit.routes import explore


class Guides(unittest.TestCase):
    def test_guide(self):
        r = explore(SpecAdapter(load_spec(SPEC)), DATA, {})
        goals: list[dict[str, Any]] = [
            {
                "id": "stream:message:0",
                "title": "<script>",
                "related": ["other"],
                "progress": [{"field": {"offset": 0, "width": 1}, "equals": 2}],
            },
            {"id": "other", "title": "Later"},
        ]
        page = guide(r, goals, b"\2")
        for s in ("&lt;script&gt;", "尚未观察到", "存档符合", "stream:branch:0"):
            self.assertIn(s, page)
        self.assertIn("未满足", guide(r, goals, b"\1"))
        self.assertNotIn("存档", guide(r, goals))
        with self.assertRaises(AdapterError):
            guide(r, goals + goals)
        with self.assertRaises(AdapterError):
            guide(r, goals, b"")

    def test_terms(self):
        rule = {"when": {"speaker": "A", "addressee": "B"}, "source": "君", "allow": ["你"], "avoid": ["您"]}
        row = {"id": "1", "speaker": "A", "addressee": "B", "original_text": "君", "translation_final": "您"}
        cases = [row, dict(row, speaker="B"), dict(row, original_text="?"), dict(row, translation_final="你")]
        self.assertEqual([r["id"] for r in speakers(cases, [rule])], ["1"])
