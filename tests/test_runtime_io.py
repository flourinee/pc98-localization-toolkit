# SPDX-License-Identifier: GPL-2.0-only
"""Shared I/O preserves original data on conflict and cleans temporary staging."""

import hashlib
import os
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/pc98-runtime"))
from pc98_toolkit import io
from pc98_toolkit.errors import AdapterError, ToolkitError


class RuntimeIoTests(unittest.TestCase):
    def test_json_hashes_and_deterministic_fingerprint(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "data.json"
            io.atomic_json(path, {"text": "中文"})
            self.assertEqual(io.read_json(path), {"text": "中文"})
            self.assertNotIn(b"\r", path.read_bytes())
            self.assertEqual(io.sha256_file(path), hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(io.fingerprint({"b": 2, "a": 1}), io.fingerprint({"a": 1, "b": 2}))

    def test_expected_hash_and_replace_failure_preserve_input_and_clean_staging(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "data.json"
            path.write_bytes(b"original")
            with self.assertRaisesRegex(ToolkitError, "manifest changed"):
                io.atomic_json(path, {"updated": True}, expected="0" * 64)
            self.assertEqual(path.read_bytes(), b"original")
            with patch.object(os, "replace", side_effect=OSError("locked destination")):
                with self.assertRaisesRegex(OSError, "locked destination"):
                    io.atomic_json(path, {"updated": True})
            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual(list(root.glob("*.tmp")), [])

    def test_competing_updates_to_one_revision_only_publish_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "master.json"
            path.write_bytes(b"original")
            expected = io.sha256_file(path)
            barrier = threading.Barrier(2, timeout=10)
            mkstemp = tempfile.mkstemp

            def stage(*args, **kwargs):
                barrier.wait()
                return mkstemp(*args, **kwargs)

            def update(value):
                try:
                    io.atomic_json(path, value, expected=expected)
                except ToolkitError:
                    return False
                return True

            with patch.object(tempfile, "mkstemp", side_effect=stage), ThreadPoolExecutor(2) as pool:
                results = list(pool.map(update, ["left", "right"]))
            self.assertEqual(results.count(True), 1)
            self.assertEqual(io.read_json(path), ["left", "right"][results.index(True)])

    def test_publication_restores_previous_files_on_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            staged, out = folder / "staged", folder / "out"
            staged.mkdir()
            out.mkdir()
            for name in ("a", "b"):
                (staged / name).write_text("new")
                (out / name).write_text("original")
            replace = Path.replace

            def fail_second(source, target):
                if source == staged / "b":
                    raise OSError("injected failure")
                return replace(source, target)

            with patch.object(Path, "replace", fail_second), self.assertRaises(OSError):
                io.publish_directory(staged, out, replace=True)
            self.assertEqual({p.name: p.read_text() for p in out.iterdir()}, {"a": "original", "b": "original"})

    def test_backup_mode_writes_previous_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "data.json"
            path.write_bytes(b"prior")
            io.atomic_json(path, {"updated": True}, expected=io.sha256_file(path), backup=True)
            self.assertEqual(path.with_name("data.json.bak").read_bytes(), b"prior")
            self.assertEqual(io.read_json(path), {"updated": True})

    def test_legacy_adapter_exception_handlers_remain_compatible(self):
        self.assertIsInstance(AdapterError("invalid input"), RuntimeError)
        self.assertIsInstance(AdapterError("invalid input"), ValueError)


if __name__ == "__main__":
    unittest.main()
