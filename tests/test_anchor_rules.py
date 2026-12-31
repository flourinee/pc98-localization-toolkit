# SPDX-License-Identifier: GPL-2.0-only
import tempfile
import unittest
from pathlib import Path
from typing import Any

from helpers import SKILLS, cli_run, dump, skill

tool = skill("localize-game-text-two-pass", "text_structure")


class Anchors(unittest.TestCase):
    def test_semantic(self):
        for original, translated, anchors, expected in (
            ("待て<wait>", "先等一下", {"0": "end"}, "先等一下<wait>"),
            ("<red>長い</red>", "好长啊", {"0": "start", "1": "end"}, "<red>好长啊</red>"),
            ("あ{name}！", "你好，！", {"0": {"before": "！"}}, "你好，{name}！"),
            ("あ{name}！", "你好，！", {"0": {"after": "，"}}, "你好，{name}！"),
            ("あ<w>！", "你好啊！", {"0": 2}, "你好<w>啊！"),
            ("あ<w>！", "你好啊！", {}, "你<w>好啊！"),
        ):
            self.assertEqual(
                tool.restore_text(tool.split_text(original), translated, anchors=anchors)["text"], expected
            )

    def test_reject_unconfirmed(self):
        rule: Any
        for rule in (
            [],
            {"2": 1},
            {"0": "end", "1": "start"},
            {"0": -1},
            {"0": True},
            {"0": {"after": ""}},
            {"0": {"before": "甲"}},
            {"0": {"after": "乙"}},
            {"0": {"after": 1}},
            {"0": {"unexpected": "甲"}},
        ):
            with self.assertRaises(ValueError):
                tool.restore_text(tool.split_text("<a>あ</a>"), "甲甲", anchors=rule)

    def test_restore_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = dump(folder / "map.json", tool.split_text("初<wait>"))
            reviewed = folder / "review.txt"
            reviewed.write_text("先等一下", encoding="utf8")
            rules = dump(folder / "anchors.json", {"0": "end"})
            out = folder / "out.txt"
            argv = [
                SKILLS / "localize-game-text-two-pass/scripts/text_structure.py",
                "restore",
                "--structure",
                source,
                "--reviewed-text",
                reviewed,
                "--out",
                out,
                "--anchors",
                rules,
            ]
            cli_run(*argv)
            self.assertEqual(out.read_text(encoding="utf8"), "先等一下<wait>")
            dump(rules, [])
            cli_run(*argv, expected=2)
