# SPDX-License-Identifier: GPL-2.0-only
"""Checks for native manifests, benchmark protocol and coverage accounting."""

import ctypes
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from helpers import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import benchmark_native as bench

from pc98_toolkit import native


class NativeCommands(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.tmp = Path(tmp).resolve()
        self.enterContext(patch.object(sys, "path", sys.path.copy()))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")))
        self.enterContext(patch("platform.processor", return_value="fixture"))
        self.enterContext(patch("platform.platform", return_value="fixture"))

    def run_command(self, name, *args):
        script = ROOT / "scripts" / (name + ".py")
        with patch.object(sys, "argv", [str(script), *map(str, args)]):
            runpy.run_path(str(script), run_name="__main__")

    def test_benchmark_backends_and_digest(self):
        fixture = self.tmp / "bench"
        for case in bench.CASES:
            bench.prepare(fixture, case, True)
            self.assertIsNotNone(bench.workload(ROOT / "skills", case, fixture, True)())
        with (
            patch.object(native, "_extension"),
            patch.object(os, "environ", dict(os.environ, PC98_BACKEND="native")),
            patch.object(native, "used_capabilities", return_value=set()),
            patch.object(bench, "workload", return_value=lambda: b"bytes"),
            self.assertRaisesRegex(RuntimeError, "unexpected backend"),
        ):
            bench.worker(SimpleNamespace(worker="diff", input=fixture, quick=True, skills_dir=ROOT / "skills"))
        with patch.object(native, "used_capabilities", return_value=set()):
            self.run_command("benchmark_native", "--quick", "--worker", "relocate", "--input", fixture)
        report = self.tmp / "bench.json"
        a = json.dumps([42, 128, "a", []])
        b = json.dumps([42, 128, "b", []])
        with (
            patch.object(subprocess, "check_output", side_effect=[a, b]),
            self.assertRaisesRegex(ValueError, "mismatch"),
        ):
            self.run_command("benchmark_native", "--case", "vram", "--compare", "--quick", "--report", report)
        with patch.object(subprocess, "check_output", return_value=a):
            self.run_command("benchmark_native", "--case", "relocate", "--compare", "--report", report)
        self.assertEqual(json.loads(report.read_text("utf8"))["cases"]["relocate"]["output"], "a")

    def test_peak_measurement(self):
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(ctypes, "windll", create=True) as dll,
            patch.object(ctypes, "WinError", create=True, return_value=OSError("counter")),
        ):
            dll.psapi.GetProcessMemoryInfo.return_value = False
            with self.assertRaisesRegex(OSError, "counter"):
                bench.peak_bytes()
            dll.psapi.GetProcessMemoryInfo.return_value = True
            self.assertEqual(bench.peak_bytes(), 0)
        usage = SimpleNamespace(ru_maxrss=17)
        resource = SimpleNamespace(getrusage=lambda _: usage, RUSAGE_SELF=0)
        with patch.dict(sys.modules, {"resource": resource}):
            for os_name, factor in (("darwin", 1), ("linux", 1024)):
                with patch.object(sys, "platform", os_name):
                    self.assertEqual(bench.peak_bytes(), 17 * factor)
