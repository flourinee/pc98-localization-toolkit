# SPDX-License-Identifier: GPL-2.0-only
import unittest

from test_relocation import digest

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.voices import candidates, cosine, playback, review

LINE = dict(id="r", speaker="A", scene="2", text="ﾀﾞ！", embedding=[1, 0])
CLIPS = [{**LINE, "id": k, "asr": "ダ", "sha256": digest(k.encode())} for k in "abc"]
PAIR = dict(
    page="page",
    start=4,
    stop=8,
    line="r",
    clips=["a", "b"],
    sources={c["id"]: c["sha256"] for c in CLIPS},
    whole=True,
    evidence="trace",
)
ONE = dict(PAIR, start=10, stop=12, clips=["b"], whole=False)


class VoiceTests(unittest.TestCase):
    def test_evidence(self):
        others = [dict(CLIPS[-1], speaker="B"), dict(CLIPS[1], scene="3")]
        record, other = candidates([LINE, dict(LINE, scene="9", text="other")], others + [CLIPS[0]])
        simple = {k: v for k, v in CLIPS[0].items() if k not in ("asr", "embedding")}
        self.assertEqual(candidates([LINE], [simple])[0]["candidates"][0]["evidence"], {"text": 1.0})
        self.assertEqual(record["candidates"][0]["clip"], "a")
        self.assertEqual(other["status"], "unmatched")
        self.assertEqual(record["candidates"][0]["evidence"]["asr"], 1)
        self.assertEqual(cosine([0, 1], [1, 0]), 0)
        for bad in ([0, 0], [1], [0, float("nan")]):
            with self.assertRaises(AdapterError):
                cosine([1, 0], bad)
        for b in (dict(PAIR, sources={"a": digest(b"")}), dict(PAIR, clips=[]), dict(PAIR, evidence=""), PAIR):
            with self.assertRaises(AdapterError):
                review([LINE], CLIPS, [b, PAIR])
        with self.assertRaises(AdapterError):
            review([LINE], others, [dict(PAIR, clips=["c"])])

    def test_playback(self):
        v = review([LINE], CLIPS, [ONE, PAIR])
        self.assertEqual((v["whole"], v["positions"], v["pairs"], v["unused"]), (1, 2, 1, ["c"]))

        def pos(n):
            return {"kind": "position", "page": "page", "offset": n}

        a, b = (dict(kind="finished", clip=c) for c in "ab")
        self.assertEqual(
            playback(v, [pos(1), pos(4), pos(5), b, a, b, pos(6), pos(8), pos(10), dict(kind="skip")]),
            [("play", "a"), ("play", "b"), ("play", "b"), ("stop", "b")],
        )
        self.assertEqual(
            playback(v, [pos(4), dict(kind="mute"), a, pos(10), dict(kind="mute", enabled=False), pos(10)]),
            [("play", "a"), ("stop", "a"), ("play", "b")],
        )
