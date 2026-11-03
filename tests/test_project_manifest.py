# SPDX-License-Identifier: GPL-2.0-only
"""Malformed projects cannot claim completion through either public entry point."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/build-pc98-release/scripts'))
import project_manifest as projects


class ProjectShapeTests(unittest.TestCase):
    def test_empty_project_fails_api_and_delivery_cli(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'project.json'
            data = projects.create('empty', 'font')
            data['stages'] = {}
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'stage graph'):
                projects.verify(data, path)
            with self.assertRaisesRegex(ValueError, 'stage graph'):
                projects.load(path)
            process = subprocess.run([sys.executable, '-X', 'utf8', '-B', projects.__file__,
                                      'verify', '--manifest', str(path), '--require-complete'],
                                     capture_output=True, text=True, encoding='utf-8')
            self.assertNotEqual(process.returncode, 0)
            self.assertIn('stage graph', process.stderr)

    def test_pending_is_consistent_but_not_ready_and_verification_is_read_only(self):
        data = projects.create('pending', 'font')
        before = copy.deepcopy(data)
        report = projects.verify(data, Path('unused.json'))
        self.assertTrue(report['ok'])
        self.assertFalse(report['ready'])
        self.assertEqual(data, before)

    def test_malformed_shapes_are_rejected(self):
        cases = [None, [], {}, {'format': projects.FORMAT}]
        for field, value in [('project', None), ('artifacts', []), ('stages', {'x': None})]:
            data = projects.create('invalid', 'font'); data[field] = value; cases.append(data)
        for field in ('status', 'depends_on', 'evidence', 'input_hashes'):
            data = projects.create('invalid', 'font'); del data['stages']['baseline'][field]; cases.append(data)
        for workflow in ('typo', None, [], 123):
            data = projects.create('invalid', 'font'); data['project']['workflow'] = workflow; cases.append(data)
        for data in cases:
            with self.subTest(data=data), self.assertRaises(ValueError):
                projects.verify(data, Path('unused.json'))

    def test_missing_artifact_fields_fail_before_file_access(self):
        for field in ('path', 'bytes', 'sha256', 'sources', 'source_hashes'):
            data = projects.create('invalid', 'font')
            item = dict(path='missing', bytes=0, sha256='0' * 64, sources=[], source_hashes={})
            del item[field]; data['artifacts']['input'] = item
            with self.subTest(field=field), self.assertRaises(ValueError):
                projects.verify(data, Path('unused.json'))

    def test_legacy_reader_keeps_default_workflow(self):
        data = {'format': projects.LEGACY, 'project': {'name': 'old'}, 'artifacts': {},
                'stages': {name: {'status': 'pending', 'evidence': []} for name in projects.DEPENDENCIES}}
        self.assertTrue(projects.verify(data, Path('unused.json'))['ok'])
        del data['stages']['baseline']
        with self.assertRaisesRegex(ValueError, 'legacy stage set'):
            projects.verify(data, Path('unused.json'))


if __name__ == '__main__':
    unittest.main()
