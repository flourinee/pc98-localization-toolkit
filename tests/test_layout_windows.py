# SPDX-License-Identifier: GPL-2.0-only
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.errors import AdapterError
from pc98_toolkit.layout import Window, audit_screen, reflow


def output(text):
    return {"kind": "text", "name": "print", "text": text}


def op(name):
    return {"kind": "control", "name": name}


class LayoutTests(unittest.TestCase):
    def test_breaks(self):
        w = Window(48, 64)
        self.assertEqual(reflow("甲乙丙。", w, {}, {}), "甲乙\n丙。")
        self.assertEqual(reflow("甲乙「丙」", w, {}, {}), "甲乙\n「丙」")
        self.assertEqual(reflow("甲乙{name}D\n\n", w, {}, {"name": "丙丁"}), "甲乙\n{name}D\n\n")
        self.assertEqual(reflow("ABCD", w, {"A": 24}, {}), "ABCD")
        for text in ("{missing}", "……", "甲。"):
            with self.assertRaises(AdapterError):
                reflow(text, Window(16, 16), {}, {})
        with self.assertRaises(AdapterError):
            Window(-1, 1)

    def test_screens(self):
        config = {
            "windows": {"w": {"width": 48, "height": 32}, "b": {"width": 16, "height": 16}},
            "initial": "w",
            "samples": {"name": ["A", "甲乙丙"]},
            "controls": {"K": "wait-line", "W": "wait", "B": "window:b", "C": "page", "M": "window:w"},
        }
        events = [
            output("甲"),
            op("W"),
            output("{name}"),
            op("K"),
            output("文"),
            op("B"),
            output("图"),
            op("M"),
            op("C"),
            {"name": "cursor", "kind": "cursor", "parameters": {"x": 8, "y": 0}},
            output("y\nz"),
        ]
        result = audit_screen(events, config)
        self.assertEqual(len(result["screens"]), 4)
        self.assertEqual([(x["char"], x["y"]) for x in result["problems"]], [("文", 32)])
        self.assertEqual(result["screens"][0]["draws"][1]["x"], 16)
        self.assertTrue(audit_screen([output("甲")], config)["ok"])
        with self.assertRaises(AdapterError):
            audit_screen([op("unknown")], config)
        with self.assertRaises(AdapterError):
            audit_screen([], config, limit=1)
