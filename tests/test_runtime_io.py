# SPDX-License-Identifier: GPL-2.0-only
"""Shared I/O preserves original data on conflict and cleans only owned staging."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/pc98-runtime'))
from pc98_toolkit import io
from pc98_toolkit.errors import AdapterError, ToolkitError


class RuntimeIoTests(unittest.TestCase):
    def test_json_hashes_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'data.json'
            io.atomic_json(path, {'text': '中文'})
            self.assertEqual(io.read_json(path), {'text': '中文'})
            self.assertNotIn(b'\r', path.read_bytes())
            self.assertEqual(io.sha256_file(path), hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(io.fingerprint({'b': 2, 'a': 1}), io.fingerprint({'a': 1, 'b': 2}))
            path.write_text('{"x": 1, "x": 2}', encoding='utf-8')
            with self.assertRaisesRegex(ToolkitError, 'duplicate JSON key'):
                io.read_json(path)

    def test_conflicting_writer_and_replace_failure_preserve_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'data.json'
            path.write_bytes(b'original')
            staged = path.with_name('data.json.tmp')
            staged.write_bytes(b'another writer')
            with self.assertRaises(FileExistsError):
                io.atomic_json(path, {'updated': True})
            self.assertEqual(staged.read_bytes(), b'another writer')
            staged.unlink()
            with patch.object(io.os, 'replace', side_effect=OSError('locked destination')):
                with self.assertRaisesRegex(OSError, 'locked destination'):
                    io.atomic_json(path, {'updated': True})
            self.assertEqual(path.read_bytes(), b'original')
            self.assertFalse(staged.exists())

    def test_changes_during_staging_are_detected_and_partial_writes_are_cleaned(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'data.json'; path.write_bytes(b'original')
            expected = io.sha256_file(path)
            with patch.object(io.os, 'fsync', side_effect=lambda _: path.write_bytes(b'external edit')):
                with self.assertRaisesRegex(ToolkitError, 'before replacement'):
                    io.atomic_json(path, {'updated': True}, expected=expected)
            self.assertEqual(path.read_bytes(), b'external edit')
            self.assertFalse(path.with_name('data.json.tmp').exists())
            with patch.object(io.os, 'fsync', side_effect=OSError('disk error')):
                with self.assertRaisesRegex(OSError, 'disk error'):
                    io.atomic_json(path, {'updated': True})
            self.assertFalse(path.with_name('data.json.tmp').exists())
            self.assertEqual(path.read_bytes(), b'external edit')

    def test_legacy_adapter_exception_handlers_remain_compatible(self):
        self.assertIsInstance(AdapterError('invalid input'), RuntimeError)
        self.assertIsInstance(AdapterError('invalid input'), ValueError)


if __name__ == '__main__':
    unittest.main()
