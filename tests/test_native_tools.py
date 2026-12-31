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
from unittest.mock import Mock, patch

from helpers import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import benchmark_native as bench
import build_native
import check_native
import coverage_native as cov

from pc98_toolkit import native
from pc98_toolkit.io import sha256_file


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

    def test_differential_suite_loads_flat_entrypoints(self):
        script = ROOT / "components/pc98-native/differential.py"
        with patch.object(sys, "argv", [str(script), str(ROOT / "skills")]):
            suite = runpy.run_path(str(script))
        self.assertEqual(suite["SKILLS"], ROOT / "skills")
        self.assertTrue(issubclass(suite["Differential"], unittest.TestCase))

    def test_build_provenance(self):
        directory = self.tmp / "build"
        directory.mkdir()
        meta = directory / "extension.txt"
        library = directory / native.FILENAME
        library.write_bytes(b"synthetic extension identity")
        package = SimpleNamespace(__file__=str(library), API_VERSION=native.API)
        pybind = SimpleNamespace(__version__="fixture", get_cmake_dir=lambda: str(self.tmp))
        with (
            patch.dict(sys.modules, {"_pc98_native": package, "pybind11": pybind}),
            patch.object(build_native, "native_revision", return_value={}),
            patch.object(subprocess, "run") as run,
            patch.object(sys, "argv", ["build", "--out", str(self.tmp)]),
        ):
            meta.write_text("wrong.so\nfixture\n1\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "expected"):
                build_native.main()
            meta.write_text(str(library) + "\nfixture\n1\n", encoding="utf8")
            package.API_VERSION = -1
            with self.assertRaisesRegex(ValueError, "incompatible"):
                build_native.main()
            package.API_VERSION = native.API
            build_native.main()
            info = json.loads((self.tmp / "package" / native.MANIFEST).read_text("utf8"))
            self.assertEqual(info["sha256"], sha256_file(library))
            self.assertTrue(info["reflection"])
            self.assertEqual(run.call_args.args[0][0], "ctest")
            with patch("bundle.native_revision", return_value={}):
                self.run_command("build_native", "--out", self.tmp)

    def test_coverage_enforces_every_unit(self):
        source = self.tmp / "input.cpp"
        metrics = {"lines": {"count": 1000000, "covered": 999999}, "branches": {"count": 0, "covered": 0}}
        report = {"data": [{"files": [{"filename": str(source)}], "totals": metrics}]}
        with self.assertRaisesRegex(ValueError, "Missing"):
            cov.require_full(report, [self.tmp / "other.cpp"])
        with self.assertRaisesRegex(ValueError, "lines"):
            cov.require_full(report, [source])
        metrics["lines"]["covered"] += 1
        with self.assertRaisesRegex(ValueError, "branches"):
            cov.require_full(report, [source])
        metrics["branches"].update(count=2, covered=2)
        cov.require_full(report, [source])
        binary = self.tmp / native.FILENAME
        binary.write_bytes(b"test")
        (self.tmp / "build").mkdir()
        meta = self.tmp / "build/extension.txt"
        meta.write_text(f"{binary}\nClang\n?\n", encoding="utf8")
        pybind = SimpleNamespace(get_cmake_dir=lambda: str(self.tmp))
        with (
            patch.dict(sys.modules, {"pybind11": pybind}),
            patch.object(subprocess, "run") as run,
            patch.object(subprocess, "check_output", return_value=json.dumps(report)),
        ):
            with self.assertRaisesRegex(ValueError, "probe"):
                cov.collect(self.tmp, "-19")
            meta.write_text(f"{binary}\nClang\n1\n", encoding="utf8")
            actual, files = cov.collect(self.tmp, "-19")
            self.assertTrue(actual["pc98_build"]["reflection"])
            self.assertIn(cov.COMPONENT / "reflected.hpp", files)
            self.assertEqual(actual["data"], report["data"])
            self.assertIn(cov.COMPONENT / "bindings.cpp", files)
            self.assertEqual(run.call_args.args[0][0], "llvm-cov-19")
        dest = self.tmp / "coverage.json"
        with (
            patch.object(sys, "argv", ["cov", "--report", str(dest)]),
            patch.object(cov, "collect", return_value=(report, [source])),
        ):
            cov.main()
        self.assertEqual(json.loads(dest.read_text("utf8")), report)
        with (
            patch.dict(sys.modules, {"pybind11": pybind}),
            patch.object(subprocess, "run"),
            patch.object(subprocess, "check_output", return_value=json.dumps(report)),
            patch.object(Path, "read_text", return_value=f"{binary}\nClang\n0\n"),
            patch.object(Path, "glob", return_value=[source]),
        ):
            self.run_command("coverage_native", "--suffix=-19", "--report", dest)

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

    def test_deployment_failures(self):
        with self.assertRaisesRegex(RuntimeError, "fail"):
            check_native.require(False, "fail")
        folder = self.tmp / "package"
        folder.mkdir()
        manifest = folder / native.MANIFEST
        manifest.write_text("{}", encoding="utf8")
        installer = Mock()
        installer.install.return_value = {"updated_components": [], "remove_native": True}
        installer.verify.return_value = {"ok": True}
        with (
            patch.object(check_native, "install", installer),
            patch.object(subprocess, "run"),
            self.assertRaisesRegex(RuntimeError, "not exercised"),
        ):
            check_native.check(manifest, None)

        def simulate(root, target, *args, native_manifest=None, dry_run=False, garbro="auto"):
            if not args and native_manifest == manifest:
                self.assertEqual(garbro, "off", "native-only checks must not download the optional GARbro dependencies")
            if native_manifest and native_manifest != manifest:
                if fail_at != "platform":
                    raise ValueError("invalid manifest")
            elif not dry_run:
                binary = target / "pc98-runtime/pc98_toolkit" / native.FILENAME
                if native_manifest:
                    binary.parent.mkdir(exist_ok=True, parents=True)
                    binary.write_bytes(b"ok")
                elif binary.exists():
                    installer.write_json()
                    binary.unlink()
            return {"updated_components": [], "remove_native": True}

        installer.install.side_effect = simulate
        installer.verify.side_effect = [{"ok": True}] * 3
        with patch.object(check_native, "install", installer), patch.object(subprocess, "run"):
            fail_at = "platform"
            with self.assertRaisesRegex(RuntimeError, "accepted bad platform"):
                check_native.check(manifest, None)
            fail_at = "drift"
            installer.verify.side_effect = [{"ok": True}] * 9 + [{"ok": False}]
            with self.assertRaisesRegex(RuntimeError, "accepted a modified"):
                check_native.check(manifest, self.tmp / "benchmark")
            installer.verify.side_effect = [{"ok": True}] * 9 + [{"ok": False}]
            installer.probe_runtime.side_effect = ValueError("hash mismatch")
            installer.uninstall.side_effect = lambda target, force: (target / "pc98-runtime").rename(target / "removed")
            with patch.dict(sys.modules, {"install": installer}):
                self.run_command("check_native", "--native-manifest", manifest)
