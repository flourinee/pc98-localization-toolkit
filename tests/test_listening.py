# SPDX-License-Identifier: GPL-2.0-only
import tempfile
import unittest
import wave
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from helpers import SKILLS, cli_run, skill

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.io import atomic_json, read_json, sha256_file
from pc98_toolkit.listening import HumanReview

command = skill("rebuild-pc98-music", "voice_review")


class Listening(unittest.TestCase):
    def setUp(self):
        self.p = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stdout = self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(StringIO()))
        self.plan = self.p / "plan.json"
        self.file = self.p / "human.json"
        self.clips = []
        for n in (1, 2):
            f = self.p / f"{n}.wav"
            with wave.open(str(f), "wb") as w:
                w.setparams((1, 1, 8000, 0, "NONE", "NONE"))
                w.writeframes(bytes([n]) * 24)
            self.clips.append(dict(id=str(n), sha256=sha256_file(f), speaker="A", scene="a", file=f.name))
        self.lines = [dict(id="L", speaker="A", scene="a", text="test")]
        self.jobs = [
            dict(id="j" + str(i), line="L", clips=seq, page="A", start=i * 8, stop=i * 8 + 8, whole=True)
            for i, seq in enumerate([["1", "2"], ["1", "2"], ["2", "1"]])
        ]
        for k, rows in [("clips", self.clips), ("lines", self.lines), ("proposals", self.jobs)]:
            atomic_json(self.p / k, rows)
        self.config = dict(
            lines="lines",
            clips="clips",
            proposals="proposals",
            edition="v1",
            root=".",
            limits={"clips": 2, "bytes": 136, "session_bytes": 272},
        )
        atomic_json(self.plan, self.config)
        self.queue = HumanReview(self.plan)
        self.common = ["--plan", str(self.plan), "--ledger", str(self.file)]

    def answer(self, batch, **extra):
        row = {"id": batch["jobs"][0]["id"], "decision": "approve", "note": "signed human fixture", "listened": True}
        return dict(batch=batch["batch"], reviewer_type="human", reviewer="synthetic test", decisions=[row | extra])

    def test_review(self):
        q, f = self.queue, self.file
        self.assertEqual(q.start(f)["pending"], 3)
        job = q.claim(f, "one")
        self.assertEqual(q.claim(f, "one"), job)
        self.assertEqual((job["pcm_bytes"], job["reserved_bytes"]), (48, 136))
        with self.assertRaisesRegex(ValueError, "active"):
            q.claim(f, "another")
        response = self.answer(job)
        for bad in (
            dict(response, reviewer_type="agent"),
            dict(response, decisions=[]),
            self.answer(job, listened=False),
            self.answer(job, decision="other"),
        ):
            before = f.read_bytes()
            with self.assertRaises(AdapterError):
                q.record(f, bad)
            self.assertEqual(f.read_bytes(), before)
        q.record(f, response)
        self.assertEqual(q.record(f, response)["pending"], 2)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            q.record(f, self.answer(job, note="changed"))
        two = q.claim(f, "one")
        self.assertIsNotNone(two["jobs"][0]["prior_listening"])
        q.record(f, self.answer(two, listened=False, reuse=two["jobs"][0]["audio_key"]))
        with self.assertRaisesRegex(ValueError, "budget"):
            q.claim(f, "one")
        three = q.claim(f, "two")
        self.assertIsNone(three["jobs"][0]["prior_listening"])
        q.record(f, self.answer(three, listened=False, decision="uncertain"))
        self.assertEqual(len(q.approved(f)), 2)
        revised = self.p / "v2"
        self.assertEqual(q.start(revised, f)["pending"], 0)
        self.lines[0]["speaker"] = "B"
        atomic_json(self.p / "lines", self.lines)
        q2 = HumanReview(self.plan)
        self.assertEqual(q2.start(self.p / "other", f)["pending"], 3)
        with self.assertRaisesRegex(ValueError, "changed review"):
            q2.status(f)
        reopened = self.p / "other"
        job = q2.claim(reopened, "next")
        q2.record(reopened, self.answer(job))
        with self.assertRaisesRegex(ValueError, "conflict"):
            q2.approved(reopened)
        (self.p / "1.wav").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "changed recording"):
            q.approved(f)

    def test_cli(self):
        def call(action, *args):
            self.assertEqual(command.main([action, *self.common, *map(str, args)]), 0)

        call("init")
        call("status")
        order = self.p / "order.json"
        call("claim", "--session", "s", "--out", order)
        with self.assertRaises(SystemExit):
            call("claim", "--session", "s", "--out", order)
        call("abandon", "--batch", read_json(order)["batch"])
        call("claim", "--session", "s", "--out", self.p / "second.json")
        answer = self.answer(read_json(self.p / "second.json"))
        atomic_json(self.p / "answer", answer)
        call("record", "--human-decisions", self.p / "answer")
        call("export", "--out", self.p / "bindings")
        self.assertEqual(len(read_json(self.p / "bindings")), 1)
        call("reopen", "--id", "j0")
        self.assertEqual(self.queue.status(self.file)["pending"], 3)
        self.assertEqual(read_json(self.file)["usage"]["s"], 272)
        result = cli_run(SKILLS / "rebuild-pc98-music/scripts/voice_review.py", "status", *self.common)
        self.assertEqual(result.stdout.count("human"), 1)
        self.assertNotIn(".wav", result.stdout)
        atomic_json(self.file, dict(read_json(self.file), active="forged"))
        with self.assertRaisesRegex(ValueError, "changed listening"):
            self.queue.status(self.file)

    def test_limits(self):
        atomic_json(self.plan, dict(self.config, limits={"clips": 1}))
        queue = HumanReview(self.plan)
        queue.start(self.file)
        with self.assertRaisesRegex(ValueError, "exceeds one batch"):
            queue.claim(self.file, "session")
        self.assertFalse(read_json(self.file)["usage"])

    def test_synthetic_competing_windows_and_handoff(self):
        # Match the project's queue sizes without copying any of its records.
        cfg = dict(self.config, limits={"clips": 322, "bytes": 50000, "session_bytes": 60000})
        atomic_json(self.plan, cfg)
        items = [dict(self.jobs[0], id=str(i), start=i % 288 * 8, stop=i % 288 * 8 + 8) for i in range(299)]
        self.assertEqual(len({r["start"] for r in items}), 288)
        atomic_json(self.p / "proposals", items[:161])
        original = HumanReview(self.plan)
        original.start(self.file)

        def decide(queue, path, session):
            order = queue.claim(path, session)
            answers = dict(
                batch=order["batch"],
                reviewer="fixture",
                reviewer_type="human",
                decisions=[
                    dict(
                        id=r["id"],
                        listened=int(r["id"]) < 174,
                        note="synthetic",
                        decision="approve" if int(r["id"]) < 174 else "uncertain",
                    )
                    for r in order["jobs"]
                ],
            )
            return queue.record(path, answers)

        self.assertEqual(decide(original, self.file, "s1")["counts"], {"approve": 161})
        atomic_json(self.p / "proposals", items)
        current = HumanReview(self.plan)
        resumed = self.p / "resumed"
        self.assertEqual(current.start(resumed, self.file)["pending"], 138)
        self.assertEqual(decide(current, resumed, "s2")["counts"], {"approve": 174, "uncertain": 125})
        self.assertEqual(len(current.approved(resumed)), 174)
