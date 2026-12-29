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

    def assert_rejected(self, schema, loader, data):
        self.assertFalse(schema.is_valid(data))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manifest.json"
            raw = json.dumps(data).encode()
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                loader(path)
            self.assertEqual(path.read_bytes(), raw)

    def test_project_option_typos_types_and_enums_fail_load_and_verify(self):
        schema = self.schema("build-pc98-release", "project-manifest.schema.json")
        change: dict[str, Any]
        for change in (
            {"workfow": "font"},
            {"run_options": {"allow_runtime_checks": "false"}},
            {"run_options": {"allow_runtime_check": False}},
            {"run_options": {"font_deployment": "rom"}},
            {"translation_options": {"local_retries": True}},
            {"translation_options": {"local_retries": 4}},
            {"translation_options": {"local_context_mode": "paragraph"}},
            {"translation_options": {"target_langauge": "zh"}},
            {"translation_options": []},
        ):
            with self.subTest(change=change):
                data: Any = project.create("test", "font")
                data["project"].update(change)
                self.assert_rejected(schema, project.load, data)
                with self.assertRaises(project.ManifestError):
                    project.verify(data, "unused.json")

    def static_master(self):
        from pc98_toolkit.static_adapter import SpecAdapter
        from pc98_toolkit.static_interpreter import decode
        from pc98_toolkit.static_op_spec import load_spec

        root = ROOT / "examples/static-interpreter"
        adapter = SpecAdapter(load_spec(root / "op-spec.json"), "SCENE.BIN")
        return text.create(decode(adapter, (root / "SCENE.BIN").read_bytes(), "SCENE.BIN"), root)

    def test_record_typos_on_text_and_controls_are_not_extension_fields(self):
        schema = self.schema("build-pc98-text-toolchain", "text-manifest.schema.json")
        valid = self.static_master()
        for is_text in (True, False):
            with self.subTest(is_text=is_text):
                data: Any = copy.deepcopy(valid)
                record = next(r for r in data["files"][0]["records"] if (r["kind"] == "text") == is_text)
                record["translation_fianl"] = "typo"
                self.assert_rejected(schema, text.load, data)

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

    def test_addressee_is_optional_text(self):
        master = self.static_master()
        schema = self.schema("build-pc98-text-toolchain", "text-manifest.schema.json")
        record = next(r for r in master["files"][0]["records"] if r["kind"] == "text")
        record["addressee"] = "A"
        schema.validate(master)
        text.validate(master)
        record["addressee"] = 1
        self.assert_rejected(schema, text.load, master)

    def test_static_interpreter_records_are_valid_manifest_inputs(self):
        master = self.static_master()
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
