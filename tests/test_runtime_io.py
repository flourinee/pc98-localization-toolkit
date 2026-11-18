# SPDX-License-Identifier: GPL-2.0-only
"""Shared I/O preserves original data on conflict and cleans temporary staging."""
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
    def test_json_hashes_and_deterministic_fingerprint(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'data.json'
            io.atomic_json(path, {'text': '中文'})
            self.assertEqual(io.read_json(path), {'text': '中文'})
            self.assertNotIn(b'\r', path.read_bytes())
            self.assertEqual(io.sha256_file(path), hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(io.fingerprint({'b': 2, 'a': 1}), io.fingerprint({'a': 1, 'b': 2}))

    def test_expected_hash_and_replace_failure_preserve_input_and_clean_staging(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'data.json'
            path.write_bytes(b'original')
            with self.assertRaisesRegex(ToolkitError, 'manifest changed'):
                io.atomic_json(path, {'updated': True}, expected='0' * 64)
            self.assertEqual(path.read_bytes(), b'original')
            with patch.object(io.os, 'replace', side_effect=OSError('locked destination')):
                with self.assertRaisesRegex(OSError, 'locked destination'):
                    io.atomic_json(path, {'updated': True})
            self.assertEqual(path.read_bytes(), b'original')
            self.assertEqual(list(root.glob('*.tmp')), [])

    def test_backup_mode_writes_previous_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'data.json'
            path.write_bytes(b'prior')
            io.atomic_json(path, {'updated': True}, expected=io.sha256_file(path), backup=True)
            self.assertEqual(path.with_name('data.json.bak').read_bytes(), b'prior')
            self.assertEqual(io.read_json(path), {'updated': True})

    def test_legacy_adapter_exception_handlers_remain_compatible(self):
        self.assertIsInstance(AdapterError('invalid input'), RuntimeError)
        self.assertIsInstance(AdapterError('invalid input'), ValueError)


if __name__ == '__main__':
    unittest.main()
