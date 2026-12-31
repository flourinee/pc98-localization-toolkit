# SPDX-License-Identifier: GPL-2.0-only
"""Exercise benchmark protocol, tiny fixtures, real CLI output and negative evidence."""

import contextlib
import io
import json
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import benchmark_entries as entries
import benchmark_workflows as workflows
import install

import migration_cases
from migration_fixtures import prepare

from pc98_toolkit import disc, native


class Benchmarks(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.folder / "report"
        self.enterContext(patch.object(sys, "path", sys.path.copy()))
        self.enterContext(patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")))
        self.enterContext(patch.object(native, "_used", set()))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        sys.path.extend(str(p) for p in (ROOT / "skills").glob("*/scripts"))
        sys.path.append(str(ROOT / "skills/build-pc98-fonts/assets"))

    def launch(self, module, *args):
        with patch.object(sys, "argv", [module.__file__, "--quick", "--out", str(self.out), *args]):
            runpy.run_path(module.__file__, run_name="__main__")

    def test_process_inputs_and_outputs(self):
        self.launch(workflows, "disc-26-0-track", "migrate-16", "build-fan-edit-8", "qnt-16-alpha-export")
        data = json.loads(self.out.read_bytes())
        self.assertEqual(data["seed"], 98)
        for case in data["cases"].values():
            self.assertTrue(case["inputs"] and case["output"]["files"])
            self.assertEqual(case["results"]["python"]["used"], [])
        for group, n in (("binary", 5), ("pages", 8), ("disc", 6), ("qnt", 12), ("vsp", 18)):
            self.assertEqual(len(workflows.cases(group)), n)
        for name in ("build-even-keep-8", "diff-2-pack", "ne-2-spread", "disc-32-10-disc", "pms8-16-flat-original"):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertTrue(prepare(Path(tmp), name)[0])
        with self.assertRaisesRegex(ValueError, "missing"):
            workflows.invoke(self.folder, ROOT / "skills", ["missing.py"], 0, "python")

    def test_repeated_publication(self):
        # Clear only the previous output within the case directory.
        row = workflows.measure(self.folder, ROOT / "skills", "qnt-16-random-export", ["python", "auto"], True)
        self.assertIn("pixels.bin", row["output"]["files"])
        with tempfile.TemporaryDirectory() as tmp:
            row = workflows.measure(Path(tmp), ROOT / "skills", "disc-24-0-track", ["python", "auto"], True)
            self.assertEqual(row["code"], 0)

    def test_instrumented_installer_protocol(self):
        def stage(source, target, native_manifest):
            where = target / "pc98-runtime/pc98_toolkit"
            where.mkdir(parents=True)
            (where / "native-manifest.json").write_bytes(native_manifest.read_bytes())

        manifest = self.folder / "native"
        manifest.write_text('{"api": 2}')
        with patch.object(install, "install", stage), patch.object(install, "verify", return_value={"ok": True}):
            cli = ["bench", "--manifest", str(manifest), "--out", str(self.out)]
            with (
                patch.object(workflows, "measure", return_value={"results": {}}),
                patch.object(sys, "argv", [*cli, "disc-22-0-track"]),
            ):
                workflows.main()
            self.assertEqual(json.loads(self.out.read_bytes())["extension"], {"api": 2})

            def child(args, check):
                Path(args[-1]).write_text("{}")

            with (
                patch("subprocess.run", child),
                patch("bundle.source_git", return_value=None),
                patch.object(sys, "argv", [*cli, "--quick", "guide-1-2-1"]),
            ):
                entries.main()
            self.assertEqual(json.loads(self.out.read_bytes())["extension"], {"api": 2})

    def test_small_entries(self):
        self.launch(entries, "fields-16")
        self.assertIn("fields-16", json.loads(self.out.read_bytes())["cases"])
        self.launch(
            entries,
            "--worker",
            str(ROOT / "skills"),
            "disc-24-64",
            "terms-8-64",
            "guide-1-8-3",
            "glyph-1",
            "fat-12",
            "fat-16",
            "encoding-2",
            "vm-5",
            "archive-8-batch",
            "archive-8-single",
            "pms8-16-stripe-decode",
            "pms16-16-random-encode",
            "vsp-16-flat-encode",
            "qnt-16-alpha-decode",
        )
        rows = json.loads(self.out.read_bytes())
        self.assertEqual(rows["archive-8-single"]["output"], rows["archive-8-batch"]["output"])
        self.assertEqual(len(entries.measure("fields-16", ["python"], False)["results"]["python"]["ms"]), 11)
        with self.assertRaises(ValueError):
            migration_cases.workload("missing-1")
        with patch.object(disc, "mode1_payloads", create=True) as unused:
            unused.return_value = bytes(2048)
            self.assertEqual(migration_cases.workload("disc-22-32")[1](), bytes(2048))
        with patch("lzss_toolkit.compress", return_value=b"x"), patch("lzss_toolkit.decompress", return_value=b"y"):
            self.assertEqual(migration_cases.workload("lzss-4")[1](), [b"y"] * 4)

    def test_invalid_install_and_drift(self):
        with patch.object(install, "install"), patch.object(install, "verify", return_value={"ok": False}):
            for module in (workflows, entries):
                with self.assertRaises(RuntimeError):
                    self.launch(module, "--manifest", str(self.out), "disc-22-0-track")
        with patch.object(migration_cases, "workload", return_value=(0, iter([0, 1]).__next__)):
            with self.assertRaisesRegex(RuntimeError, "output mismatch"):
                entries.measure("probe", ["python"], False)
        with patch.object(native, "used_capabilities", side_effect=[[], ["unexpected"]]):
            with self.assertRaisesRegex(RuntimeError, "backend changed"):
                entries.measure("fields-16", ["python"], False)
        with patch.object(workflows, "invoke", side_effect=[(1, 1, [], "one"), (1, 1, [], "two")]):
            with self.assertRaisesRegex(ValueError, "changed output"):
                workflows.measure(self.folder, ROOT / "skills", "disc-22-0-track", ["python"], False)

    def test_sector_failures_are_not_retried(self):
        with patch.object(native, "resolve") as resolve:
            resolve.return_value.return_value = b"abc"
            self.assertEqual(disc.mode1_payloads(b"", 0), b"abc")
            for message in ("bad EDC", "internal error"):
                resolve.return_value.side_effect = ValueError(message)
                with self.assertRaisesRegex(ValueError, message):
                    disc.mode1_payloads(b"", 0)
