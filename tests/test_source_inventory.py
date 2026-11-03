# SPDX-License-Identifier: GPL-2.0-only
"""Git and explicit inventories select source independently of stray local files."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import bundle


class SourceInventoryTests(unittest.TestCase):
    def test_git_selects_tracked_paths_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); scripts = root / 'scripts'; scripts.mkdir()
            tracked = scripts / 'source.py'; tracked.write_bytes(b'# source\n')
            bundle.git_command(root, 'init', '-q')
            bundle.git_command(root, 'add', 'scripts/source.py')
            (scripts / 'source.py.tags').write_bytes(b'local output')
            self.assertEqual(bundle.source_files(root), [tracked])

    def test_no_git_release_requires_a_hashed_inventory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); (root / 'scripts').mkdir()
            path = root / 'scripts/source.py'; path.write_bytes(b'# source\n')
            with self.assertRaisesRegex(ValueError, 'explicit SOURCE_MANIFEST'):
                bundle.source_files(root, require_manifest=True)
            manifest = root / 'SOURCE_MANIFEST.json'
            entry = {'path': 'scripts/source.py', 'bytes': path.stat().st_size, 'sha256': bundle.sha256(path)}
            data = {'format': 'pc98-toolkit-source-v1', 'files': [entry]}
            manifest.write_text(json.dumps(data), encoding='utf-8')
            (root / 'scripts/stray.py').write_bytes(b'local')
            self.assertEqual(bundle.source_files(root, require_manifest=True), [path])
            path.write_bytes(b'# changed\n')
            with self.assertRaisesRegex(ValueError, 'hash/size'):
                bundle.source_files(root, require_manifest=True)

    def test_inventory_rejects_duplicate_traversing_and_missing_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); (root / 'scripts').mkdir()
            (root / 'scripts/a.py').write_bytes(b'')
            for names in (['../x'], ['scripts/../x'], ['C:/x'], ['/x'], ['scripts/a.py'] * 2,
                          ['scripts/missing.py'], ['scripts\\a.py']):
                with self.subTest(names=names), self.assertRaises(ValueError):
                    bundle.listed_source_files(root, names)


if __name__ == '__main__':
    unittest.main()
