# SPDX-License-Identifier: GPL-2.0-only
"""Malformed projects cannot claim completion through either public entry point."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/build-pc98-release/scripts"))
import project_manifest as projects

from pc98_toolkit import project_manifest as runtime
from pc98_toolkit.contracts import ProjectManifest
from pc98_toolkit.io import atomic_json


class ProjectShapeTests(unittest.TestCase):
    def test_empty_project_fails_api_and_delivery_cli(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "project.json"
            data = projects.create("empty", "font")
            data["stages"] = {}
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "stage graph"):
                projects.verify(data, path)
            with self.assertRaisesRegex(ValueError, "stage graph"):
                projects.load(path)
            process = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-B",
                    projects.__file__,
                    "verify",
                    "--manifest",
                    str(path),
                    "--require-complete",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertNotEqual(process.returncode, 0)
            self.assertIn("stage graph", process.stderr)

    def test_pending_is_consistent_but_not_ready_and_verification_is_read_only(self):
        data = projects.create("pending", "font")
        before = copy.deepcopy(data)
        report = projects.verify(data, Path("unused.json"))
        self.assertTrue(report["ok"])
        self.assertFalse(report["ready"])
        self.assertEqual(data, before)

    def test_malformed_top_level_shapes_are_rejected(self):
        value: object
        workflow: object
        # Simulate untrusted JSON before any ProjectManifest contract has been established.
        data: Any
        cases: list[Any] = [None, [], {}, {"format": projects.FORMAT}]
        for field, value in [("project", None), ("artifacts", []), ("stages", {})]:
            data = projects.create("invalid", "font")
            data[field] = value
            cases.append(data)
        for workflow in ("typo", None, [], 123):
            data = projects.create("invalid", "font")
            data["project"]["workflow"] = workflow
            cases.append(data)
        for data in cases:
            with self.subTest(data=data), self.assertRaises(projects.ManifestError):
                projects.verify(data, Path("unused.json"))

    def test_legacy_reader_keeps_default_workflow(self):
        data: ProjectManifest = {
            "format": projects.LEGACY,
            "project": {"name": "old"},
            "artifacts": {},
            "stages": {name: {"status": "pending", "evidence": []} for name in projects.DEPENDENCIES},
        }
        self.assertTrue(projects.verify(data, Path("unused.json"))["ok"])
        del data["stages"]["baseline"]
        with self.assertRaisesRegex(ValueError, "legacy stage set"):
            projects.verify(data, Path("unused.json"))


class ProjectUpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "project.json"
        self.proof = self.path.with_name("proof.bin")
        self.proof.write_bytes(b"proof")
        self.data = projects.create("fixture", "font", dependencies={"left": [], "right": []})
        projects.add_artifact(self.data, self.path, "input", self.proof)

    def test_cli_rejects_updates_based_on_an_old_revision(self):
        def competing_write(*args, **kwargs):
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    projects.__file__,
                    "set-stage",
                    "--manifest",
                    str(self.path),
                    "--stage",
                    "right",
                    "--status",
                    "complete",
                    "--evidence",
                    "input",
                ],
                capture_output=True,
                check=True,
            )
            return atomic_json(*args, **kwargs)

        for args in (
            ["set-stage", "--stage", "left", "--status", "complete", "--evidence", "input"],
            ["add-artifact", "--role", "extra", "--path", str(self.proof)],
        ):
            with self.subTest(command=args[0]):
                self.path.write_text(json.dumps(self.data), encoding="utf-8-sig")
                errors = StringIO()
                with (
                    patch.object(sys, "argv", [projects.__file__, *args, "--manifest", str(self.path)]),
                    patch.object(runtime, "atomic_json", side_effect=competing_write),
                    redirect_stderr(errors),
                    self.assertRaises(SystemExit) as error,
                ):
                    runtime.main()
                self.assertEqual(error.exception.code, 2)
                self.assertIn("manifest changed", errors.getvalue())
                current = projects.load(self.path)
                self.assertEqual(current["stages"]["right"]["status"], "complete")
                self.assertEqual(current["stages"]["left"]["status"], "pending")
                self.assertNotIn("extra", current["artifacts"])

    def test_cycle_rejection_keeps_artifacts_and_history_unchanged(self):
        projects.add_artifact(self.data, self.path, "derived", self.proof, ["input"])
        before = copy.deepcopy(self.data)
        with self.assertRaisesRegex(ValueError, "cycle"):
            projects.add_artifact(self.data, self.path, "input", self.proof, ["derived"])
        self.assertEqual(self.data, before)

    def test_role_prefix_does_not_invalidate_an_unrelated_artifact(self):
        other = self.proof.with_name("other.bin")
        other.write_bytes(b"other")
        projects.add_artifact(self.data, self.path, "input:other", other)
        projects.set_stage(self.data, self.path, "left", "complete", ["input"])
        other.write_bytes(b"changed")
        result = projects.verify(self.data, self.path)
        self.assertFalse(result["ok"])
        self.assertEqual(result["stale_stages"], {})
        projects.add_artifact(self.data, self.path, "derived", self.proof, ["input"])
        self.assertEqual(self.data["stages"]["left"]["status"], "complete")

    def test_snapshot_hex_case_does_not_change_evidence_identity(self):
        projects.add_artifact(self.data, self.path, "derived", self.proof, ["input"])
        for name in self.data["stages"]:
            projects.set_stage(self.data, self.path, name, "complete", ["derived"])
        for stage in self.data["stages"].values():
            stage["input_hashes"] = {k: v.lower() if v else v for k, v in stage["input_hashes"].items()}
        for artifact in self.data["artifacts"].values():
            artifact["source_hashes"] = {k: v.lower() if v else v for k, v in artifact["source_hashes"].items()}
        before = copy.deepcopy(self.data)
        self.assertTrue(projects.verify(self.data, self.path)["ready"])
        self.assertEqual(before, self.data)
        self.proof.write_bytes(b"other")
        self.assertFalse(projects.verify(self.data, self.path)["ok"])

    def test_one_artifact_snapshot_per_stage_update(self):
        with patch.object(runtime, "sha256", wraps=runtime.sha256) as hash_file:
            projects.set_stage(self.data, self.path, "left", "complete", ["input"])
            hash_file.assert_called_once()
            self.proof.write_bytes(b"other")
            with self.assertRaisesRegex(ValueError, "evidence"):
                projects.set_stage(self.data, self.path, "right", "complete", ["input"])
            self.assertEqual(hash_file.call_count, 2)


if __name__ == "__main__":
    unittest.main()
