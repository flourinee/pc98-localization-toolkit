# SPDX-License-Identifier: GPL-2.0-only
"""Offline checks for the toolkit's integration with the external IDA-MCP CLI."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import doctor

from pc98_toolkit import ida
from pc98_toolkit.io import sha256_file


class IdaSessionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.input = self.folder / "测试 sample.bin"
        self.input.write_bytes(b"fixture")
        self.cli = self.folder / "tools" / "idamcp-hub"
        self.cli.parent.mkdir()
        self.cli.touch()
        self.config = self.folder / "local.json"
        self.config.write_text(
            json.dumps(
                {
                    "format": "pc98-toolkit-local-config-v1",
                    "ida": {"cli": "tools/idamcp-hub", "python": sys.executable},
                }
            ),
            encoding="utf-8",
        )
        self.row = {"instance_id": "i-a", "input_file": str(self.input), "headless": True}
        self.meta = {"input_file": str(self.input), "hash": sha256_file(self.input), "bits": 16}

    def replies(self, rows, *results):
        return [
            "idamcp-hub 5.2.0",
            json.dumps({"ida_python": sys.executable}),
            json.dumps(rows),
            *(json.dumps(value) for value in results),
        ]

    def test_default_is_offline_and_qualified_paths_are_relative_to_config(self):
        with patch.object(subprocess, "run") as run:
            result = doctor.inspect(self.config)
        self.assertTrue(result["native_paths"]["ida.cli"]["exists"])
        self.assertNotIn("ida_mcp", result)
        run.assert_not_called()

    def test_uv_bin_outside_path_and_no_fallback_for_explicit_missing_path(self):
        binary = self.folder / ("idamcp-hub.exe" if os.name == "nt" else "idamcp-hub")
        binary.touch()
        env = dict(os.environ, UV_TOOL_BIN_DIR=str(self.folder))
        with patch.object(os, "environ", env), patch("shutil.which", return_value=None):
            self.assertEqual(ida.resolve_cli("idamcp-hub", ROOT), binary)
            self.assertIsNone(ida.resolve_cli("missing/idamcp-hub", self.folder))

    def test_idle_requires_no_database_and_never_opens_one(self):
        with patch.object(ida, "_run", side_effect=self.replies([])) as run:
            result = doctor.inspect(self.config, check_ida=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["ida_mcp"]["status"], "idle")
        run.assert_called_with(self.cli, "instances", "list", "--json")
        with patch.object(ida, "_run", side_effect=self.replies([])):
            self.assertFalse(doctor.inspect(self.config, ida_input=self.input)["ok"])

    def test_multiple_or_stale_selection_never_routes_to_latest(self):
        rows = [self.row, {**self.row, "instance_id": "i-b"}]
        for selected, status in [(None, "instance_ambiguous"), ("gone", "instance_not_found")]:
            with patch.object(ida, "_run", side_effect=self.replies(rows)) as run:
                result = doctor.inspect(self.config, check_ida=True, instance_id=selected)
            self.assertFalse(result["ok"])
            self.assertEqual(result["ida_mcp"]["status"], status)
            self.assertEqual(run.call_count, 3)

    def test_even_the_sole_instance_is_pinned_for_metadata(self):
        for selected in (None, "i-a"):
            rows = [self.row] if selected is None else [self.row, {**self.row, "instance_id": "i-b"}]
            with patch.object(ida, "_run", side_effect=self.replies(rows, self.meta)) as run:
                result = doctor.inspect(self.config, instance_id=selected, ida_input=self.input)
            run.assert_called_with(
                self.cli, "tool", "call", "get_metadata", "--id", "i-a", "--timeout", "10", "--params", "{}"
            )
            self.assertTrue(result["ok"])
            self.assertEqual(result["ida_mcp"]["metadata"], self.meta)

    def test_reject_wrong_path_missing_hash_changed_hash_and_error_payloads(self):
        for update in (
            {"input_file": "other"},
            {"hash": None},
            {"hash": "0" * 64},
            {"error": {"code": "instance_ambiguous"}},
        ):
            with patch.object(ida, "_run", side_effect=self.replies([self.row], {**self.meta, **update})):
                result = doctor.inspect(self.config, ida_input=self.input)
            self.assertFalse(result["ok"])
            self.assertEqual(result["ida_mcp"]["status"], "error")

    def test_wrong_interpreter_and_malformed_list_fail(self):
        for replies in (
            ["idamcp-hub 5.2.0", json.dumps({"ida_python": str(self.cli)})],
            self.replies({}),
            self.replies([self.row, self.row]),
            ["idamcp-hub 5.2.0", "bad json"],
        ):
            with patch.object(ida, "_run", side_effect=replies):
                self.assertFalse(doctor.inspect(self.config, check_ida=True)["ok"])

    def test_cli_failures_are_reported_without_tracebacks(self):
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("idamcp-hub", 20)):
            result = doctor.inspect(self.config, check_ida=True)
        self.assertIn("timed out", result["ida_mcp"]["error"])
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 3, "No instance", "")):
            result = doctor.inspect(self.config, check_ida=True)
        self.assertIn("No instance", result["ida_mcp"]["error"])
