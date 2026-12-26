# SPDX-License-Identifier: GPL-2.0-only
"""Public schemas and runtime loaders agree on core manifest contracts."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/pc98-runtime'))
from pc98_toolkit import project_manifest as project, text_manifest as text


class SchemaContractTests(unittest.TestCase):
    def schema(self, skill, name):
        schema = json.loads((ROOT / 'skills' / skill / 'assets' / name).read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(schema)
        return Draft202012Validator(schema)

    def test_project_shapes_match_and_legacy_workflow_default_survives(self):
        schema = self.schema('build-pc98-release', 'project-manifest.schema.json')
        valid: Any = project.create('fixture', 'font')
        valid['artifacts']['input'] = dict(path='input.bin', bytes=1, sha256='a' * 64, sources=[], source_hashes={})
        cases = [valid]
        legacy_default = copy.deepcopy(valid); del legacy_default['project']['workflow']; cases.append(legacy_default)
        value: object
        for field, value in [('stages', {}), ('project', None), ('artifacts', [])]:
            data = copy.deepcopy(valid); data[field] = value; cases.append(data)
        data = copy.deepcopy(valid); del data['project']['name']; cases.append(data)
        data = copy.deepcopy(valid); data['project']['workflow'] = 'misspelled'; cases.append(data)
        invalid = copy.deepcopy(valid); invalid['stages']['baseline']['status'] = 'typo'; cases.append(invalid)
        invalid_fields: dict[str, Any] = {"bytes": -1, "sources": [3], "sha256": "f"*63}
        for key, invalid_value in invalid_fields.items():
            invalid = copy.deepcopy(valid)
            invalid["artifacts"]["input"][key] = invalid_value
            cases.append(invalid)
        for data in cases:
            with self.subTest(data=data):
                try:
                    project.validate_shape(data); accepted = True
                except ValueError:
                    accepted = False
                self.assertEqual(schema.is_valid(data), accepted)
        self.assertTrue(schema.is_valid(valid))

    def test_static_interpreter_records_are_valid_manifest_inputs(self):
        from pc98_toolkit.static_adapter import SpecAdapter
        from pc98_toolkit.static_interpreter import decode
        from pc98_toolkit.static_op_spec import load_spec

        root = ROOT / "examples/static-interpreter"
        adapter = SpecAdapter(load_spec(root / "op-spec.json"), "SCENE.BIN")
        decoded = decode(adapter, (root / "SCENE.BIN").read_bytes(), "SCENE.BIN")
        master = text.create(decoded, root)
        schema = self.schema("build-pc98-text-toolchain", "text-manifest.schema.json")
        schema.validate(master)
        self.assertTrue(any(row.get("parameters") for row in master["files"][0]["records"]))

    def test_text_shapes_match_and_second_pass_remains_optional(self):
        schema = self.schema('build-pc98-text-toolchain', 'text-manifest.schema.json')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); (root / 'text.bin').write_bytes(b'A')
            valid: Any = text.create({'adapter_id': 'fixture', 'files': [{'file': 'text.bin', 'records': [
                {'id': 'line', 'kind': 'text', 'offset': 0, 'length': 1, 'raw_hex': '41', 'original_text': 'A'}]}]}, root)
            cases = [valid]
            legacy = copy.deepcopy(valid); del legacy['files'][0]['records'][0]['translation_second']; cases.append(legacy)
            for key in ('original_text', 'translation_draft', 'translation_final', 'notes', 'scope', 'raw_hex'):
                data = copy.deepcopy(valid); del data['files'][0]['records'][0][key]; cases.append(data)
            data = copy.deepcopy(valid); data['files'][0]['records'][0]['scope'] = 'invalid'; cases.append(data)
            data = copy.deepcopy(valid); data['adapter_id'] = 'unknown'; cases.append(data)
            data = copy.deepcopy(valid); data['files'][0]['records'][0]['translation_final'] = 17; cases.append(data)
            for data in cases:
                with self.subTest(data=data):
                    try:
                        text.validate(data); accepted = True
                    except ValueError:
                        accepted = False
                    self.assertEqual(schema.is_valid(data), accepted)
            self.assertTrue(schema.is_valid(valid))


if __name__ == '__main__':
    unittest.main()
