# SPDX-License-Identifier: GPL-2.0-only
"""Bounded disk I/O, all-or-nothing batch registration and independent verification."""

from __future__ import annotations

import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

from helpers import dump, fixture, make_op_report

from pc98_toolkit import io
from pc98_toolkit import project_manifest as pm
from pc98_toolkit.errors import ManifestError


class BatchRegistration(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.data = pm.create("demo", workflow="music")
        self.manifest = dump(self.root / "project.json", self.data)
        self.files = self.root / "files"
        self.files.mkdir()
        self.one = self.files / "one.bin"
        self.two = self.files / "two.bin"
        self.one.write_bytes(b"111")
        self.two.write_bytes(b"222")
        self.rows = [dict(role="out", path="two.bin", sources=["src"]), dict(role="src", path="one.bin")]
        self.batch = dump(self.files / "batch.json", dict(artifacts=self.rows))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(StringIO()))

    def run_cli(self, command: str, *args: object) -> int:
        with patch.object(
            sys, "argv", ["project_manifest.py", command, "--manifest", str(self.manifest), *map(str, args)]
        ):
            return pm.main()

    def test_cli_resolves_relative_paths_forward_references_and_independent_reports(self):
        self.assertEqual(self.run_cli("add-artifacts", "--batch", self.batch), 0)
        updated = pm.load(self.manifest)
        self.assertEqual(updated["artifacts"]["out"]["source_hashes"], {"src": pm.sha256(self.one)})
        self.assertEqual(updated["artifacts"]["out"]["path"], "files/two.bin")
        before = self.manifest.read_bytes()
        self.run_cli("add-artifacts", "--batch", self.batch)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.one.write_bytes(b"444")
        report = self.root / "report.json"
        self.assertEqual(self.run_cli("verify", "--report", report), 1)
        self.assertIn("source src changed", report.read_text())
        for output in (self.one, self.manifest, report):
            with self.assertRaises(SystemExit):
                self.run_cli("verify", "--report", output)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertEqual(self.one.read_bytes(), b"444")
        self.run_cli("add-artifacts", "--batch", self.batch)
        self.assertEqual(len(pm.load(self.manifest)["artifact_history"]), 2)

    def test_hash_once_per_distinct_file_then_verify_with_fresh_reads(self):
        rows = []
        for i in range(92):
            f = self.files / f"{i:04}.map"
            f.write_bytes(bytes([i]))
            rows.append({"role": f.name, "path": f})
        rows.append({"role": "alias", "path": rows[0]["path"], "sources": ["0000.map"]})
        with patch.object(pm, "sha256", wraps=pm.sha256) as hashed:
            pm.add_artifacts(self.data, self.manifest, rows)
            self.assertEqual(hashed.call_count, 92)
            self.assertTrue(pm.verify(self.data, self.manifest)["ok"])
            self.assertEqual(hashed.call_count, 184)
            (self.files / "0000.map").write_bytes(b"x")
            self.assertFalse(pm.verify(self.data, self.manifest)["ok"])

    def test_invalidation_is_transitive_and_independent_stages_survive(self):
        data = pm.create("sample", "font", dependencies={"left": [], "right": []})
        other = self.root / "unrelated"
        other.touch()
        pm.add_artifacts(
            data,
            self.manifest,
            [
                dict(role="output", path=self.two, sources=["parent"]),
                dict(role="parent", path=self.two, sources=["root"]),
                dict(role="root", path=self.one),
                dict(role="unrelated", path=other),
            ],
        )
        pm.set_stage(data, self.manifest, "left", "complete", ["output"])
        pm.set_stage(data, self.manifest, "right", "complete", ["unrelated"])
        self.one.write_bytes(b"333")
        before = deepcopy(data)
        with self.assertRaisesRegex(ValueError, "stale"):
            pm.add_artifacts(data, self.manifest, [dict(role="new", path=self.two, sources=["output"])])
        self.assertEqual(before, data)
        pm.add_artifact(data, self.manifest, "root", self.one)
        self.assertEqual(data["stages"]["left"]["status"], "stale")
        self.assertEqual(data["stages"]["right"]["status"], "complete")
        other.unlink()
        pm.add_artifact(data, self.manifest, "test", self.two)
        self.assertEqual(data["stages"]["right"]["status"], "stale")

    def test_invalid_graph_and_input_rollback(self):
        src = {"role": "src", "path": self.one}
        cases: list[Any] = [
            [],
            {},
            [None],
            [src, src],
            [{"path": self.two, "role": " "}],
            [dict(src, extra=False)],
            [dict(src, sources=[1])],
            [dict(src, path=self.manifest)],
            [dict(src, sources=["missing"])],
            [dict(src, sources=["src"])],
            [dict(src, path=self.root / "missing")],
        ]
        for request in cases:
            before = deepcopy(self.data)
            with self.assertRaises(ManifestError):
                pm.add_artifacts(self.data, self.manifest, request)
            self.assertEqual(before, self.data)
        dump(self.batch, {"wrong": []})
        with self.assertRaises(SystemExit):
            self.run_cli("add-artifacts", "--batch", self.batch)

    def test_mutations_are_detected_before_and_during_publish(self):
        first = self.manifest.read_bytes()
        original = io.atomic_json

        def race(*args, **kwargs):
            self.one.write_bytes(b"xxx")
            return original(*args, **kwargs)

        with patch.object(pm, "atomic_json", side_effect=race), self.assertRaises(SystemExit):
            self.run_cli("add-artifacts", "--batch", self.batch)
        self.assertEqual(first, self.manifest.read_bytes())
        snapshot = pm._project_evidence

        def different_size(*args, **kwargs):
            self.two.write_bytes(b"BBBB")
            return snapshot(*args, **kwargs)

        with patch.object(pm, "_project_evidence", side_effect=different_size), self.assertRaises(SystemExit):
            self.run_cli("add-artifacts", "--batch", self.batch)
        self.assertEqual(first, self.manifest.read_bytes())

        def writer(*args, **kwargs):
            self.manifest.write_bytes(b"concurrent writer")
            return original(*args, **kwargs)

        with patch.object(pm, "atomic_json", side_effect=writer), self.assertRaises(SystemExit):
            self.run_cli("add-artifacts", "--batch", self.batch)
        self.assertEqual(self.manifest.read_bytes(), b"concurrent writer")

    def test_op_registration_gate_runs_once_for_complete_candidate(self):
        data = pm.create("example")
        text = fixture(self.root)
        report = make_op_report(self.root, text)
        with patch.object(pm, "op_gate", wraps=pm.op_gate) as gate:
            pm.add_artifacts(
                data,
                self.manifest,
                [
                    dict(role="op_static_report", path=report, sources=["rebuilt_stream"]),
                    dict(role="rebuilt_stream", path=self.root / "op-rebuilt/F0.BIN", sources=["text_manifest"]),
                    dict(role="text_manifest", path=self.root / "op-master.json"),
                ],
            )
            self.assertEqual(gate.call_count, 1)
        self.assertTrue(pm.verify(data, self.manifest)["op_static"]["ok"])
        (self.root / "op-rebuilt/F0.BIN").write_bytes(b"broken")
        self.assertFalse(pm.verify(data, self.manifest)["op_static"]["ok"])
