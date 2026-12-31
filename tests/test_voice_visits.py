# SPDX-License-Identifier: GPL-2.0-only
import unittest

from test_voices import CLIPS, LINE, PAIR

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.voices import candidates, playback, review, similarity


class VoiceVisits(unittest.TestCase):
    def test_manual_review_for_empty_normalization(self):
        pending = dict(LINE, text="……！？")
        result = candidates([pending, LINE], [dict(pending, id="p"), CLIPS[0]])
        self.assertEqual(result[0], dict(id="r", status="review", reason="no-lexical-text", candidates=[]))
        self.assertEqual([m["clip"] for m in result[1]["candidates"]], ["a"])
        self.assertEqual(similarity("……", "！"), 0)

    def test_polling_and_reentry(self):
        index = review([LINE], CLIPS, [PAIR])
        first = dict(kind="position", page="page", offset=4, visit_id=1)
        second = dict(first, visit_id="new")
        a = dict(kind="finished", clip="a", visit_id=1)
        b = dict(kind="finished", clip="b", visit_id=1)
        events = [first, first, a, b, first, second, a, second, dict(a, visit_id="new"), first]
        self.assertEqual(
            playback(index, events),
            [("play", "a"), ("play", "b"), ("play", "a"), ("play", "b"), ("stop", "b"), ("play", "a")],
        )
        with self.assertRaises(AdapterError):
            playback(index, [dict(first, visit_id=False)])
