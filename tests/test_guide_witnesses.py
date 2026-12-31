# SPDX-License-Identifier: GPL-2.0-only
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.errors import AdapterError
from pc98_toolkit.guides import guide, speakers


class Witnesses(unittest.TestCase):
    def test_grouping(self):
        def sample(x, taken=True, condition="A"):
            return {
                "initial": {"x": x},
                "status": "end",
                "constraints": [{"condition": condition, "step": 0}],
                "events": [
                    {"record_id": "branch", "taken": taken},
                    {"record_id": "goal", "step": 1, "state_before": {"value": x + 1}},
                ],
            }

        routes = [sample(x) for x in range(256)]
        routes.extend([sample(0, False), sample(0, condition="<B>")])
        html = guide({"format": "pc98-routes-v1", "routes": routes}, [{"id": "goal", "title": "Goal"}])
        self.assertEqual(html.count("<details>"), 3)
        self.assertIn("256 组输入", html)
        self.assertIn("&quot;x&quot;:255", html)
        self.assertIn("&quot;value&quot;:256", html)
        self.assertIn("&lt;B&gt;", html)

    def test_speaker_scope(self):
        def matches(text, term="君", match="boundary"):
            row = dict(id="r", original_text=text, translation_final="!", speaker="A")
            rule = dict(when={}, source=term, allow=["你"], match=match)
            return bool(speakers([row], [rule]))

        self.assertFalse(matches("暴君"))
        self.assertFalse(matches("君主"))
        self.assertTrue(matches("暴君、君は？"))
        self.assertTrue(matches("君"))
        self.assertTrue(matches("暴君", match="substring"))
        self.assertFalse(matches("君は", match="exact"))
        self.assertFalse(matches("Linus", "Lin"))
        self.assertTrue(matches("Lin!", "Lin"))
        with self.assertRaises(AdapterError):
            matches("君", match="unknown")
