# SPDX-License-Identifier: GPL-2.0-only
import unittest

from test_anchor_rules import tool


class StrictAnchors(unittest.TestCase):
    def test_review_risks(self):
        for original, translated, risk in (
            ("来ません{name}。", "没来。", "offset-overflow"),
            ("待て<wait>", "先等一下", "shifted-end"),
            ("あ{name}！", "你好！", "punctuation-boundary"),
            ("<red>長い</red>", "好长", "translated-context"),
        ):
            structure = tool.split_text(original, record_id="line")
            report = tool.restore_text(structure, translated)
            self.assertEqual(report["anchor_risks"][0], {"order": 0, "reason": risk})
            with self.assertRaisesRegex(ValueError, "line: explicit anchors"):
                tool.restore_text(structure, translated, strict_anchors=True)
            anchored = tool.restore_text(
                structure,
                translated,
                strict_anchors=True,
                anchors={str(i["order"]): "offset" for i in structure["items"]},
            )
            self.assertEqual(report["text"], anchored["text"])
            self.assertNotIn("anchor_risks", anchored)
        self.assertEqual(tool.restore_text(tool.split_text("原文\n"), "译文", strict_anchors=True)["text"], "译文\n")
