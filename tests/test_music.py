# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic PCM and driver events only."""

import json
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from itertools import islice
from pathlib import Path
from typing import Any

SKILLS = Path(__file__).resolve().parents[1] / "skills"
sys.path.insert(0, str(SKILLS / "pc98-runtime"))
sys.path.insert(0, str(SKILLS / "rebuild-pc98-music/scripts"))
import audit_audio

from pc98_toolkit.music import Loop, common_loop, frame_loop, read_loop, smooth_repeat, volume_update, write_loop


class MusicTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.original = self.root / "original.wav"
        self.path = self.root / "loop.wav"
        self.pcm = struct.pack("<12h", *range(1, 11), 0, 0)
        with wave.open(str(self.original), "wb") as wav:
            wav.setparams((1, 2, 8000, 0, "NONE", ""))
            wav.writeframes(self.pcm)
        self.loop = Loop(3, 10)
        write_loop(self.original, self.path, self.loop)
        evidence = self.root / "events"
        evidence.write_bytes(b"test")
        self.track: dict[str, Any] = dict(
            path=self.path.name,
            sha256=audit_audio.sha(self.path),
            ending="loop",
            expected_duration_seconds=12 / 8000,
            tail_seconds=2 / 8000,
            ending_evidence=dict(path=evidence.name, sha256=audit_audio.sha(evidence)),
            active_channels=["a", "b"],
            loops_per_channel={"a": 3, "b": 2},
            loop=dict(
                start=3,
                end_exclusive=10,
                loop_ticks=[2, 8],
                channel_intro_period_ticks={"a": [0, 2], "b": [2, 3]},
                timers=[[0, 1.5 / 8000], [4, 1 / 8000]],
            ),
        )

    def test_periods_and_timer_carry(self):
        self.assertEqual(common_loop({"a": (0, 2), "b": (2, 3)}, 14), Loop(8, 14))
        self.assertEqual(frame_loop(Loop(2, 8), 8000, self.track["loop"]["timers"]), self.loop)
        for timers in ([], [[1, 1]], [[0, 1], [0, 2]], [[0, -1]], [[0, float("nan")]]):
            with self.assertRaises(ValueError):
                frame_loop(self.loop, 8000, timers)
        for table in ({}, {"a": [0, 0]}, {"a": [5, 7]}):
            with self.assertRaises(ValueError):
                common_loop(table, 8)

    def test_smpl_preserves_pcm_and_unknown_chunks(self):
        self.assertEqual(read_loop(self.path), self.loop)
        self.assertEqual(struct.unpack_from("<II", self.path.read_bytes(), -16), (3, 9))
        with wave.open(str(self.path), "rb") as wav:
            self.assertEqual(wav.readframes(12), self.pcm)
        with self.assertRaises(ValueError):
            write_loop(self.path, self.path, None)
        write_loop(self.original, self.path, self.loop)
        for end in (13, 100):
            with self.assertRaises(ValueError):
                write_loop(self.original, self.root / "bad.wav", Loop(0, end))
        data = bytearray(self.original.read_bytes())
        data.extend(b"JUNK" + struct.pack("<I", 3) + b"abc\0")
        struct.pack_into("<I", data, 4, len(data) - 8)
        self.original.write_bytes(data)
        copy = self.root / "copy.wav"
        write_loop(self.original, copy, None)
        self.assertEqual(copy.read_bytes(), data)
        marked = self.root / "marked.wav"
        write_loop(copy, marked, self.loop)
        restored = self.root / "restored.wav"
        write_loop(marked, restored, None)
        self.assertEqual(restored.read_bytes(), data)

    def test_queue_resume_and_final_release(self):
        self.assertEqual(list(self.loop.queue(12, 1)), [(0, 12, False)])
        self.assertEqual(list(self.loop.queue(12, 1, 2)), [(2, 12, False)])
        for passes in (1, 2, 3, 5):
            expected = list(range(3)) + list(range(3, 10)) * passes + [10, 11]
            for elapsed in range(len(expected) + 2):
                spans = list(self.loop.queue(12, passes, elapsed))
                if elapsed == 0:
                    self.assertEqual(len(spans), passes)
                self.assertEqual([i for a, b, _ in spans for i in range(a, b)], expected[elapsed:])
                if spans:
                    self.assertFalse(spans[-1][2])
                    self.assertTrue(all(s[2] for s in spans[:-1]))
        self.assertEqual(list(islice(self.loop.queue(12), 3)), [(0, 10, True), (3, 10, True), (3, 10, True)])
        self.assertEqual(self.loop.position(710, 12), 3)
        with self.assertRaises(ValueError):
            self.loop.position(0, 12, 0)

    def test_repeat_blend_leaves_final_pass_intact(self):
        repeat = smooth_repeat(self.pcm, self.loop, 1, 2)
        self.assertEqual(repeat[18:20], self.pcm[4:6])
        self.assertEqual(repeat[:14], self.pcm[:14])
        self.assertEqual(repeat[20:], self.pcm[20:])
        self.assertEqual(smooth_repeat(self.pcm, self.loop, 1, 2, 0), self.pcm)
        self.assertEqual(smooth_repeat(self.pcm, Loop(0, 10), 1, 2), self.pcm)
        self.assertEqual(struct.unpack("<12h", self.pcm)[9], 10)

    def test_stereo_seam_and_invalid_pcm(self):
        for width in (1, 2, 3, 4):
            pcm = b"".join(
                v.to_bytes(width, "little", signed=width != 1)
                for i in range(12)
                for v in (i, 255 - i if width == 1 else -i)
            )
            repeat = smooth_repeat(pcm, self.loop, 2, width)
            stride = width * 2
            self.assertEqual(repeat[9 * stride : 10 * stride], pcm[2 * stride : 3 * stride])
            self.assertEqual(repeat[10 * stride :], pcm[10 * stride :])
        data = bytearray(self.original.read_bytes())
        struct.pack_into("<I", data, 40, len(self.pcm) - 1)
        self.original.write_bytes(data)
        with self.assertRaises(ValueError):
            write_loop(self.original, self.root / "partial.wav", self.loop)

    def test_audit_evidence(self):
        report = audit_audio.audit_track(self.track, self.root)
        self.assertEqual(report["status"], "verified", report)
        self.assertNotIn("runtime_playback", report)
        self.assertEqual(
            report["loop"],
            dict(intro_frames=3, loop_frames=7, tail_frames=2, seam_delta=[-6], timing="periods_and_frames"),
        )
        changes: dict[str, Any]
        for changes in (
            dict(start=2),
            dict(end_exclusive=11),
            dict(loop_ticks=[1, 8]),
            dict(timers=[[0, 1 / 8000]]),
            dict(channel_intro_period_ticks={"a": [0, 1]}),
        ):
            track = dict(self.track, loop={**self.track["loop"], **changes})
            self.assertEqual(audit_audio.audit_track(track, self.root)["status"], "failed")
        for changes in (
            dict(tail_seconds=0),
            dict(ending="natural", loop=None),
            dict(path=self.original.name, sha256=audit_audio.sha(self.original)),
        ):
            self.assertEqual(audit_audio.audit_track(dict(self.track, **changes), self.root)["status"], "failed")
        bad = bytearray(self.path.read_bytes())
        struct.pack_into("<I", bad, len(bad) - 12, 12)
        self.path.write_bytes(bad)
        with self.assertRaises(ValueError):
            read_loop(self.path)

    def test_envelope_dispatch(self):
        self.assertEqual(volume_update(64, "ssg", True), (64, False))
        for kind, envelope in (("ssg", False), ("fm", False), ("fm", True)):
            self.assertEqual(volume_update(8, kind, envelope), (8, True))
        event = dict(tick=0, channel="4", kind="ssg", software_envelope=True, level=64, writes=[])
        old = dict(event, writes=[0])
        self.track.update(volume_events=[event], volume_events_before=[old])
        report = audit_audio.audit_track(self.track, self.root)
        self.assertEqual(report["status"], "verified")
        self.assertTrue(report["volume_issues_before"][0]["unexpected_zero"])
        for bad in (old, dict(event, kind="fm"), dict(event, tick=1), dict(event, software_envelope=1)):
            self.track["volume_events"] = [bad]
            self.assertEqual(audit_audio.audit_track(self.track, self.root)["status"], "failed")

    def test_plan_protects_inputs(self):
        plan = self.root / "plan.json"
        plan.write_text(json.dumps(dict(format="pc98-audio-validation-v1", tracks=[self.track])), encoding="utf8")
        self.assertTrue(audit_audio.audit(plan)["ok"])
        for path in (plan, self.path, self.root / "events"):
            with self.assertRaises(ValueError):
                audit_audio.audit(plan, report_path=path)

    def test_cli_loop_and_volume(self):
        plan, report = self.root / "plan.json", self.root / "report.json"
        event = dict(tick=0, channel="4", kind="ssg", software_envelope=True, level=64, writes=[])
        self.track.update(volume_events=[event])
        for writes, code in (([], 0), ([0], 1)):
            event["writes"] = writes
            plan.write_text(json.dumps(dict(format="pc98-audio-validation-v1", tracks=[self.track])), encoding="utf8")
            run = subprocess.run(
                [sys.executable, "-B", audit_audio.__file__, "--plan", plan, "--report", report], capture_output=True
            )
            self.assertEqual(run.returncode, code, run.stderr)
            result = json.loads(report.read_bytes())
            self.assertEqual(result["ok"], not writes)
            self.assertEqual(result["tracks"][0]["loop"]["timing"], "periods_and_frames")
