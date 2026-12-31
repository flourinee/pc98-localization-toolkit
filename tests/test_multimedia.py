# SPDX-License-Identifier: GPL-2.0-only
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from test_relocation import DATA, SPEC, SpecAdapter, digest, load_spec, relocate

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.multimedia import cues, interval_score, move_windows, verify_clips


class Media(unittest.TestCase):
    def test_map(self):
        self.assertEqual(interval_score([0, 1, 4], [10, 11, 14]), 1)
        events = [dict(stream="A", offset=i, track=i) for i in range(3)] + [dict(stream="A", offset=5, track=None)]
        choices = [
            dict(stream="A", offset=i, original=i, replacement=r, evidence="cue") for i, r in enumerate([None, 5])
        ]
        self.assertEqual([r["decision"] for r in cues(events, choices)], ["silent", "substitute", "fallback", "stop"])
        with self.assertRaises(AdapterError):
            cues(events[:1], choices)
        _, report = relocate(SpecAdapter(load_spec(SPEC)), DATA, {7: "LONG"})
        window = dict(page="stream", start=7, stop=11)
        self.assertEqual(move_windows([window], {"stream": report})[0]["stop"], 13)
        with self.assertRaises(AdapterError):
            move_windows([dict(window, stop=9)], {"stream": report})

    def test_pcm(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "v.wav"
            with wave.open(str(p), "wb") as w:
                w.setparams((1, 2, 16000, 0, "NONE", "NONE"))
                w.writeframes(bytes(33000))
            clip = dict(file=p.name, id=1, sha256=digest(p.read_bytes()))
            self.assertEqual(verify_clips(p.parent, [clip])[0]["frames"], 16500)
            p.write_bytes(p.read_bytes()[:-2])
            with self.assertRaisesRegex(ValueError, "identity"):
                verify_clips(p.parent, [clip])
            with self.assertRaisesRegex(ValueError, "truncated"):
                verify_clips(p.parent, [dict(clip, sha256=digest(p.read_bytes()))])
