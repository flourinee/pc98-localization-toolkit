# SPDX-License-Identifier: GPL-2.0-only
import random
import unittest

from helpers import skill

from pc98_toolkit.guides import guide

terms = skill("translate-pc98-text", "terminology")


class Indexes(unittest.TestCase):
    def test_literals_overlap_aliases_and_order(self):
        rng = random.Random(98)
        words = ["", "東京", "京都", "都", "東", ".*", "[", "日", "aa", "aaa", "aba", "ba"]
        index = {word: [i, i + 4] for i, word in enumerate(words)}
        match = terms._matcher(index)
        for _ in range(80):
            text = "".join(rng.choices(words, k=9))
            self.assertEqual(match(text), sorted({i for word, ids in index.items() if word in text for i in ids}))

        ledger = dict(
            format="pc98-terminology-v1",
            version="1",
            terms=[
                dict(id=str(i), source="東京", aliases=["都", "東京"], status="approved", approved_translation=str(i))
                for i in range(3)
            ],
        )
        report = terms.audit_terms(ledger, [dict(id="r", original_text="東京都東京", effective_text="0")])
        self.assertEqual([x["terms"] for x in report["conflicts"]], [["0", "1"], ["0", "2"], ["1", "2"]])
        self.assertEqual([x["term_id"] for x in report["review_candidates"]], ["1", "2"])

    def test_common_spelling_without_conflict(self):
        ledger = dict(
            format="pc98-terminology-v1",
            version="1",
            terms=[dict(id=str(i), source="同", status="approved", approved_translation="same") for i in range(2)],
        )
        self.assertTrue(terms.audit_terms(ledger, [])["ok"])

    def test_long_prefix_falls_through_and_units_are_preserved(self):
        from test_spec_text import make_spec
        from test_static_interpreter import rule

        from pc98_toolkit.font_codec import LoadedFontMap, encode_mapped_text
        from pc98_toolkit.static_adapter import SpecAdapter

        adapter = SpecAdapter(make_spec(rule("long", "4142"), rule("short", "41")))
        self.assertEqual([x.name for x in adapter.parse(b"ABA")], ["long", "short"])
        text = "aa" + "".join(chr(i) for i in range(0x4E00, 0x4F04)) + "汉汉"
        mapping = LoadedFontMap.from_mapping({"汉": b"\xf0\x40"})
        units: list[bytes] = []
        raw = encode_mapped_text(text, mapping, units=units, fallback_encoding="utf8", mapping_policy="unencodable")
        self.assertEqual(raw, text[:-2].encode() + b"\xf0\x40" * 2)
        self.assertEqual(b"".join(units), raw)
        self.assertEqual(len(units), len(text))

    def test_first_goal_and_earlier_decisions_only(self):
        events = [
            dict(record_id=name, step=i, state_before={"seen": i}, taken=True) for i, name in enumerate(("a", "b", "a"))
        ]
        report = guide(
            dict(format="pc98-routes-v1", routes=[dict(initial={}, events=events, status="halt")]),
            [dict(id=name, title=name) for name in ("a", "b", "z")],
        )
        self.assertNotIn("seen&quot;:2", report)
        self.assertEqual(report.count("<p>尚未观察到</p>"), 1)
        self.assertEqual(report.count("[[&quot;a&quot;, true]]"), 1)
