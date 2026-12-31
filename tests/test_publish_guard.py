# SPDX-License-Identifier: GPL-2.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from helpers import tm

from pc98_toolkit.io import atomic_json, sha256_file


class GuardTests(unittest.TestCase):
    def test_historical_public_imports_share_the_same_helpers(self):
        from pc98_toolkit import io, multimedia, patches, saves, targets

        self.assertIs(targets.publish, io.publish)
        self.assertIs(saves.publish, io.publish)
        self.assertIs(patches.publish, io.publish)
        self.assertIs(multimedia.source_path, io.source_path)
        self.assertIs(patches.source_path, io.source_path)

    def test_guard_checks_preconditions_after_revision_check_before_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "project.json"
            atomic_json(path, {"version": 0})
            before = path.read_bytes()
            revision = sha256_file(path)
            guard = Mock(side_effect=ValueError("source changed"))
            with self.assertRaisesRegex(ValueError, "manifest changed"):
                atomic_json(path, {}, expected="old", before_replace=guard)
            guard.assert_not_called()
            with self.assertRaisesRegex(ValueError, "source changed"):
                atomic_json(path, {}, expected=revision, before_replace=guard)
            guard.assert_called_once_with()
            self.assertEqual(before, path.read_bytes())
            self.assertEqual(list(root.iterdir()), [path])
            atomic_json(path, {"version": 1}, expected=revision, before_replace=Mock())
            self.assertEqual(tm.read_json(path), {"version": 1})
