# SPDX-License-Identifier: GPL-2.0-only
"""No emulator is needed. Process mocks exercise the host-side probe lifecycle."""

import argparse
import io
import json
import os
import random
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

from helpers import ROOT, SKILLS, cli, dump, skill, tool

DEBUG = SKILLS / "debug-pc98-dosbox-x/scripts"
probe = skill("debug-pc98-dosbox-x", "run_probe")
vram = skill("debug-pc98-dosbox-x", "compare_vram")
lzss = skill("game-compression-codecs", "lzss_toolkit")
example = tool(ROOT / "scripts", "run_example")


class ProbeLifecycle(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.game = self.root / "game"
        self.game.mkdir()
        self.exe = self.game / "TEST.COM"
        self.exe.write_bytes(b"test")
        self.font = self.game / "base.bmp"
        self.font.write_bytes(b"font")
        self.plan: dict[str, Any] = dict(
            entry=self.exe.name,
            inputs=[dict(source=self.exe.name, sha256=probe.digest(self.exe))],
            font=dict(path="game/base.bmp", mode="bmp", sha256=probe.digest(self.font)),
            outputs=[dict(path="DONE.BIN", bytes=4)],
            args=["hi there"],
        )
        self.plan_path = self.root / "plan.json"
        self.out = self.root / "out"
        self.emulator = self.root / "emulator"
        self.emulator.write_bytes(b"placeholder")

    def job(self, **updates):
        dump(self.plan_path, dict(self.plan, **updates))
        return probe.preflight(
            argparse.Namespace(plan=self.plan_path, emulator=self.emulator, game_dir=self.game, out_dir=self.out)
        )

    def test_preflight_non_dos_names_collisions_and_bad_metadata(self):
        core = self.plan["inputs"][0]
        cases: list[dict[str, Any]] = [
            dict(inputs=[]),
            dict(inputs=[core, core]),
            dict(font=dict(self.plan["font"], mode="file")),
            dict(inputs=[core, dict(core, target="PROBEFNT.BMP")]),
            dict(outputs=[dict(path="O", bytes=False)]),
            dict(entry="longfilename.exe"),
            dict(outputs=[dict(path="TEST.COM/sub", bytes=1)]),
            dict(entry="OTHER.COM"),
            dict(args=["a&echo"]),
            dict(timeout_seconds=True),
            dict(cycles=0),
        ]
        for item in cases:
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.job(**item)
        with self.assertRaises(ValueError):
            probe.checked_hash(self.font, "bad")
        for name in ["", "a\nb", "a<", ".", "a/../b"]:
            with self.assertRaises(ValueError):
                probe.relative(name)
        same = self.job(
            inputs=[core, dict(source=self.font.name, target="PROBEFNT.BMP", sha256=probe.digest(self.font))]
        )
        self.assertIn('"hi there"', probe.config_text(same))
        same["run_options"]["allow_runtime_checks"] = False
        with self.assertRaises(ValueError):
            probe.run(same)
        self.assertFalse(self.out.exists())
        self.emulator = self.root / "missing"
        with self.assertRaises(FileNotFoundError):
            self.job()

    @staticmethod
    def emulator_mock(cwd, stdout, *, error="", exit_code=None):
        child = Mock(pid=13, returncode=exit_code)
        child.poll.return_value = exit_code
        if error != "no-font":
            stdout.write(b"DOSBox-X version fixture\nANEX86.BMP/FREECG98.BMP font loaded\nFONT.ROM loaded")
        done = Path(cwd) / "DONE.BIN"
        if error not in ("exit", "timeout"):
            done.write_bytes(b"PC98")
        if error == "timeout":
            child.wait.side_effect = [subprocess.TimeoutExpired("emulator", 1), 0]
        if error == "unstable":
            child.terminate.side_effect = lambda: done.write_bytes(b"!")
        return child

    def test_reporting_and_owned_process_cleanup(self):
        for error, code, reason in [
            ("exit", 1, "before expected"),
            ("timeout", None, "TimeoutError"),
            ("unstable", None, "Output changed"),
            ("no-font", None, "confirmation"),
            ("abnormal", 2, "abnormally"),
            ("exited", 0, ""),
            ("running", None, ""),
        ]:
            self.out = self.root / error
            with self.subTest(error=error):
                job = self.job(font=dict(self.plan["font"], mode="rom"), font_port_readback=True)
                ticks = [0, 0, 10**4, 10**4] if error == "timeout" else [0] * 12

                def start(*a, cwd, stdout, err=error, exit_code=code, **kw):
                    return self.emulator_mock(cwd, stdout, error=err, exit_code=exit_code)

                with patch("subprocess.Popen", side_effect=start), patch.object(probe, "time") as clock:
                    clock.monotonic.side_effect = ticks
                    result = probe.run(job)
                self.assertEqual(result["ok"], not reason, result)
                self.assertIn(reason, result.get("error", ""))
                self.assertEqual(result["owned_pid"], 13)
                self.assertEqual(result, json.loads((self.out / "run-report.json").read_text("utf8")))
                if not reason:
                    self.assertEqual(result["outputs"][0]["sha256"], probe.digest(self.out / "DONE.BIN"))
                    self.assertEqual(result["emulator_version_from_log"], "fixture")
                if error == "timeout":
                    self.assertTrue(result["stop_reason"].startswith("killed_owned_probe"))

    def test_cli_plan_only_and_preflight_failure(self):
        self.job()
        args = ["--plan", self.plan_path, "--game-dir", self.game, "--emulator", self.emulator, "--out-dir", self.out]
        path = DEBUG / "run_probe.py"
        self.assertTrue(json.loads(cli(path, *args, "--check").stdout)["preflight_only"])
        self.assertFalse(self.out.exists())
        self.assertFalse(json.loads(cli(path, *args, "--out-dir", self.game, expected=1).stdout)["ok"])
        with (
            patch.object(probe, "run", return_value={"ok": True}) as run,
            patch.object(sys, "argv", ["run_probe", *map(str, args)]),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(probe.main(), 0)
            run.assert_called_once()

    def test_selftest_validation_using_synthetic_process(self):
        def start(*a, cwd, stdout, **kw):
            if (Path(cwd) / "SPIN.COM").exists():
                return self.emulator_mock(cwd, stdout, error="timeout")
            return self.emulator_mock(cwd, stdout, exit_code=0)

        out = self.root / "stub"
        previous = list(sys.path)
        try:
            sys.path.insert(0, str(DEBUG))
            args = ["self_test", "--out-dir", str(out), "--emulator", str(self.emulator), "--font", str(self.font)]
            with (
                patch.object(sys, "argv", args),
                patch("subprocess.Popen", side_effect=start),
                patch.object(probe, "time") as clock,
                redirect_stdout(io.StringIO()),
            ):
                clock.monotonic.side_effect = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 50, 50]
                ns = runpy.run_path(str(DEBUG / "self_test.py"), run_name="__main__")
            with self.assertRaises(AssertionError):
                ns["require_error"](lambda: None, ValueError)
            with (
                patch.object(
                    sys, "argv", ["self_test", "--out-dir", str(self.root / "partial"), "--font", str(self.font)]
                ),
                self.assertRaisesRegex(ValueError, "both"),
            ):
                ns["main"]()
        finally:
            sys.path[:] = previous
        self.assertTrue(json.loads((out / "self-test.json").read_text("utf8"))["ok"])
        for inp in (self.game, self.game / "missing"):
            cli(
                DEBUG / "compare_vram.py",
                inp,
                inp,
                "--palette-format",
                "brg4-planar",
                "--out-dir",
                self.out,
                expected=2,
            )
        success = cli(
            DEBUG / "compare_vram.py",
            out / "a",
            out / "a",
            "--palette-format",
            "brg4-planar",
            "--out-dir",
            self.out,
            "--no-previews",
        )
        self.assertTrue(json.loads(success.stdout)["identical"])


class CodecScenarios(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(redirect_stdout(io.StringIO()))

    def test_parameter_domain_and_stream_failures(self):
        params: list[dict[str, Any]] = [dict(n=7), dict(f=20), dict(pos_mode="unknown"), dict(fill=256)]
        for bad in params:
            with self.assertRaises(ValueError):
                lzss.Params(**bad)
        for src, expected in [(b"", -1), (b"", 1), (b"\x01", 1), (b"\x00", 3)]:
            with self.assertRaises(ValueError):
                lzss.decompress(src, expected, lzss.Params())
        for raw in [b"ABCD" * 5000, b"abc" + bytes(range(96)) + b"abc", b"abcEabcDabcE"]:
            spec = lzss.Params(n=32, f=10, flags_msb=True, len_high=True)
            self.assertEqual(lzss.decompress(lzss.compress(raw, spec), len(raw), spec), raw)

    def test_standalone_and_bound_codec_results(self):
        raw = b"ABABABAB"
        options = lzss.Params()
        with patch.object(lzss, "_has_runtime", return_value=False):
            with patch.object(os, "environ", {**os.environ, "PC98_BACKEND": "native"}), self.assertRaises(ValueError):
                lzss.compress(raw, options)
            with patch.object(os, "environ", {**os.environ, "PC98_BACKEND": "python"}):
                encoded = lzss.compress(raw, options)
        with patch.object(lzss, "_resolve", return_value=lambda data, params: encoded):
            self.assertEqual(lzss.compress(raw, options), encoded)
        with patch.object(lzss, "_resolve", return_value=lambda data, size, params: raw):
            self.assertEqual(lzss.decompress(encoded, len(raw), options), raw)

    def test_codec_cli_sanity_and_detecting_corruption(self):
        source, compressed, restored = (self.tmp / name for name in ("source", "packed", "out"))
        source.write_bytes(b"ABCD" * 256)
        path = SKILLS / "game-compression-codecs/scripts/lzss_toolkit.py"
        cli(path, "compress", source, compressed, "--preset", "okumura")
        cli(path, "decompress", compressed, restored, "--params", "abs:4078:32", "--size", source.stat().st_size)
        self.assertEqual(restored.read_bytes(), source.read_bytes())
        cli(path, "compress", source, source, expected=1)
        state = random.getstate()
        self.addCleanup(random.setstate, state)
        with (
            patch.object(lzss, "decompress", side_effect=[b"bad", b"bad", ValueError("corrupt")] + [b"wrong"] * 128),
            patch.object(lzss, "compress", return_value=b""),
        ):
            self.assertEqual(lzss.main(["selftest"]), 1)
        self.assertEqual(lzss.main(["selftest"]), 0)

    def test_example_readback_and_protected_outputs(self):
        out = self.tmp / "example"
        path = ROOT / "scripts/run_example.py"
        cli(path, "--out", out)
        cli(path, "--out", out)
        for key in ["synthetic_fixture", "semantic_reference_preserved", "no_edit_identity"]:
            self.assertTrue(json.loads((out / "example-report.json").read_text("utf8"))[key])
        with self.assertRaises(ValueError):
            example.run(out, self.tmp)
        cli(path, "--out", SKILLS, expected=2)
        with self.assertRaisesRegex(RuntimeError, "failure"):
            example.command(Path("-c"), 'raise SystemExit("failure")')
