# SPDX-License-Identifier: GPL-2.0-only
import tempfile
import unittest
import wave
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from helpers import ROOT, SKILLS, cli_run, skill
from test_disc_v4 import mode_one

from pc98_toolkit.io import atomic_json, read_json, sha256_file

prod = skill("build-pc98-release", "production")
script = SKILLS / "build-pc98-release/scripts/production.py"


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.p = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(redirect_stderr(StringIO()))
        self.enterContext(redirect_stdout(StringIO()))

    def run_plan(self, task, config, result=0):
        plan = self.p / "plan.json"
        atomic_json(plan, config)
        target = self.p / task
        self.assertEqual(prod.main([task, "--plan", str(plan), "--out", str(target)]), result)
        return target

    def test_install(self):
        sample = ROOT / "examples/production/plan.json"
        prod.process("build", sample, self.p / "built")
        self.assertEqual(read_json(self.p / "built/targets.json")["targets"]["dos"]["bytes"], 28)
        (self.p / "before").mkdir()
        (self.p / "after").mkdir()
        for name in ("before", "after"):
            (self.p / name / "A.BIN").write_bytes(name.encode())
        self.run_plan("patch", dict(original="before", target="after", files=["A.BIN"]))
        params = dict(original="before", package="patch")
        self.assertEqual((self.run_plan("install", params) / "A.BIN").read_bytes(), b"after")
        self.assertEqual((self.run_plan("restore", params) / "A.BIN").read_bytes(), b"before")
        with self.assertRaises(SystemExit):
            self.run_plan("migrate", {})
        with self.assertRaises(SystemExit):
            self.run_plan("cues", {})

    def test_reports(self):
        report = self.p / "report.json"
        cli_run(
            SKILLS / "build-pc98-text-toolchain/scripts/static_interpreter.py",
            "explore",
            "--spec",
            ROOT / "examples/static-interpreter/op-spec.json",
            "--input",
            ROOT / "examples/static-interpreter/SCENE.BIN",
            "--plan",
            ROOT / "examples/production/routes.json",
            "--output",
            report,
        )
        self.run_plan("guide", dict(routes="report.json", goals=[dict(title="Test", id="SCENE.BIN:message:1")]))
        atomic_json(self.p / "line", [])
        self.run_plan("roles", dict(lines="line", rules=[]))
        self.run_plan("cues", dict(events=[], confirmed=[]))
        summary = self.p / "built/dos/relocation.json"
        prod.process("build", ROOT / "examples/production/plan.json", self.p / "built")
        self.run_plan("windows", dict(windows="line", maps={"SCENE.BIN": str(summary)}))
        atomic_json(self.p / "trace", dict(complete=True, events=[dict(name="p", kind="text", text="中文")]))
        atomic_json(self.p / "profile", dict(initial="A", windows={"A": {"width": 16, "height": 16}}))
        self.run_plan("screen", dict(trace="trace", profile="profile"), 1)
        result = self.run_plan("wrap", dict(window=dict(width=16, height=32), text="中文"))
        self.assertEqual(read_json(result)["text"], "中\n文")
        cli_run(script, "wrap", "--plan", self.p / "plan.json", "--out", self.p / "cli.json")

    def test_disc(self):
        asset = self.p / "audio"
        asset.mkdir()
        wav = asset / "clip.wav"
        with wave.open(str(wav), "wb") as f:
            f.setparams((1, 1, 8000, 0, "NONE", "NONE"))
            f.writeframes(b"\x80" * 64)
        atomic_json(self.p / "clips", [dict(id=1, scene="x", text="hello", file=wav.name, sha256=sha256_file(wav))])
        atomic_json(self.p / "empty", [])
        self.run_plan("voices", dict(lines="empty", clips="clips", bindings="empty", root="audio"))
        atomic_json(self.p / "bare.json", dict(lines="empty", clips="clips"))
        prod.process("voices", self.p / "bare.json", self.p / "bare-result.json")
        iso = self.run_plan("iso", dict(root="audio", files={"V.WAV": wav.name})).read_bytes()
        self.assertEqual((self.run_plan("extract", dict(image="iso")) / "V.WAV").read_bytes(), wav.read_bytes())
        raw = b"".join(mode_one(i, iso[i * 2048 : (i + 1) * 2048]) for i in range(len(iso) // 2048))
        (self.p / "raw").write_bytes(raw)
        (self.p / "sheet").write_text("[CloneCD]\n[TRACK 1]\nMODE=1\nINDEX 1=0")
        self.run_plan("inspect", dict(image="raw", sheet="sheet"))
