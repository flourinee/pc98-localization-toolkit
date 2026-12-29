# SPDX-License-Identifier: GPL-2.0-only
import json
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, SKILLS, cli_run, tool

from pc98_toolkit.io import atomic_json, read_json
from pc98_toolkit.report_logs import view

process = tool(SKILLS / "pc98-runtime", "plan_tools").process


class Plans(unittest.TestCase):
    def setUp(self):
        self.p = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.plan = ROOT / "examples/production/plan.json"
        self.old = self.p / "old"
        self.new = self.p / "new"

    def test_reload_and_report(self):
        script = SKILLS / "pc98-runtime/plan_tools.py"
        cli_run(script, "build", "--plan", self.plan, "--out", self.old)
        summary = cli_run(
            script,
            "impact",
            "--plan",
            self.plan,
            "--out",
            self.p / "preview",
            "--baseline",
            self.old,
            "--log-dir",
            self.p / "logs",
        )
        self.assertEqual(json.loads(summary.stdout)["counts"]["changes"], 2)
        self.assertEqual(read_json(self.p / "preview")["reuse"], ["dos", "win16"])
        self.assertEqual(view(self.p / "logs", "detail", channel="changes", filters={"id": "dos"})["total"], 1)
        self.assertFalse(self.new.exists())
        rebuilt = process("build", self.plan, self.new, baseline=self.old)
        self.assertEqual(rebuilt, read_json(self.old / "targets.json"))
        for task in ("wrap", "install"):
            with self.assertRaisesRegex(ValueError, "baseline"):
                process(task, self.plan, self.new, baseline=self.old)
        cli_run(script, "impact", "--plan", self.plan, "--out", self.old, expected=2)

        plan = read_json(self.plan)
        plan["translations"] = str(self.plan.parent / plan["translations"])
        del plan["targets"]["win16"]
        dos = plan["targets"]["dos"]
        for key in ("source", "spec"):
            dos[key] = str(self.plan.parent / dos[key])
        dos["capacity"] = 27
        atomic_json(self.p / "changed", plan)
        cli_run(
            script,
            "impact",
            "--plan",
            self.p / "changed",
            "--out",
            self.p / "result",
            "--baseline",
            self.old,
            "--log-dir",
            self.p / "other",
            expected=1,
        )
        self.assertEqual(view(self.p / "other", "issues")["total"], 1)
        self.assertEqual(view(self.p / "other", "detail", channel="changes")["total"], 2)

    def test_minimal_text_install(self):
        dest = self.p / "skills"
        cli_run(ROOT / "scripts/install.py", "install", "--target", dest, "--skill", "build-pc98-text-toolchain")
        self.assertFalse((dest / "build-pc98-release").exists())
        self.assertFalse((dest / "build-pc98-fonts").exists())
        config = self.p / "wrap"
        atomic_json(config, dict(text="前后", window=dict(width=16, height=48)))
        cli_run(dest / "pc98-runtime/plan_tools.py", "wrap", "--plan", config, "--out", self.p / "preview", "--summary")
        self.assertEqual(read_json(self.p / "preview")["text"], "前\n后")

    def test_task_name_plan_config_and_inline_control(self):
        with self.assertRaisesRegex(ValueError, "unknown production task"):
            process("cue", self.p / "missing", self.new)
        plan = self.p / "wrap.json"
        atomic_json(plan, dict(text="前<w>后", inline_controls=["<w>"], window=dict(width=32, height=16)))
        config = read_json(SKILLS / "build-pc98-release/config/defaults.json")
        config["context"]["production_plan"] = "wrap.json"
        atomic_json(self.p / "config", config)
        cli_run(SKILLS / "pc98-runtime/plan_tools.py", "wrap", "--config", self.p / "config", "--out", self.new)
        self.assertEqual(read_json(self.new)["text"], "前<w>后")
