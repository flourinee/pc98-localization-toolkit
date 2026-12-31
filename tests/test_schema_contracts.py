# SPDX-License-Identifier: GPL-2.0-only
"""Public schemas and runtime loaders agree on core manifest contracts."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/pc98-runtime"))
from pc98_toolkit import contracts, options
from pc98_toolkit import project_manifest as project
from pc98_toolkit import text_manifest as text
from pc98_toolkit.errors import ToolkitError


class SchemaContractTests(unittest.TestCase):
    def schema(self, skill, name):
        schema = json.loads((ROOT / "skills" / skill / "assets" / name).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        return Draft202012Validator(schema)

    def assert_rejected(self, schema, loader, data):
        self.assertFalse(schema.is_valid(data))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manifest.json"
            raw = json.dumps(data).encode()
            path.write_bytes(raw)
            with self.assertRaises(ToolkitError):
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

    def test_closed_fields_track_the_public_contracts(self):
        master = self.schema("build-pc98-text-toolchain", "text-manifest.schema.json").schema
        file = master["properties"]["files"]["items"]
        manifest = self.schema("build-pc98-release", "project-manifest.schema.json").schema
        fields = manifest["properties"]
        for shape, contract in (
            (master, contracts.TextManifest),
            (file, contracts.TextFile),
            (file["properties"]["records"]["items"], contracts.TextRecord),
            (manifest, contracts.ProjectManifest),
            (fields["project"], contracts.ProjectInfo),
            (fields["project"]["properties"]["run_options"], contracts.RunOptions),
            (fields["stages"]["additionalProperties"], contracts.Stage),
            (fields["artifacts"]["additionalProperties"], contracts.Artifact),
            (fields["artifact_history"]["items"], contracts.ArtifactHistory),
        ):
            with self.subTest(contract=contract):
                self.assertIs(shape["additionalProperties"], False)
                self.assertEqual(set(shape["properties"]), set(contract.__annotations__))
        translation = fields["project"]["properties"]["translation_options"]
        self.assertEqual(set(translation["properties"]), set(options.TRANSLATION_OPTION_KEYS))

    def test_project_nested_objects_and_archived_artifacts(self):
        schema = self.schema("build-pc98-release", "project-manifest.schema.json")
        valid: Any = project.create("fixture", "font")
        artifact = dict(path="input", bytes=0, sha256="a" * 64, sources=[], source_hashes={})
        valid["artifacts"]["input"] = artifact
        valid["artifact_history"] = [{"role": "input", "entry": dict(artifact)}]
        valid["project"].update(translation_options={"local_model": None}, version_control={"backend": "git"})
        schema.validate(valid)
        project.validate_shape(valid)
        cases: list[tuple[tuple[Any, ...], str, Any]] = [
            ((), "artifacs", {}),
            ((), "artifact_history", {}),
            (("project",), "created_utc", False),
            (("project",), "completion_scope", None),
            (("project",), "version_control", []),
            (("project",), "omitted_checks", [0]),
            (("stages",), "", valid["stages"]["baseline"]),
            (("stages", "baseline"), "input_hashes", {"": None}),
            (("stages", "baseline"), "update_utc", None),
            (("stages", "baseline"), "updated_utc", False),
            (("stages", "baseline"), "invalidated_reason", 1),
            (("stages", "baseline"), "legacy_status", "done"),
            (("artifacts",), "", artifact),
            (("artifacts", "input"), "registered_utc", 0),
            (("artifacts", "input"), "source_hashes", {"": None}),
            (("artifact_history", 0), "role", False),
            (("artifact_history", 0), "old", {}),
            (("artifact_history", 0), "entry", None),
            (("artifact_history", 0, "entry"), "bytes", True),
            (("artifact_history", 0, "entry"), "sha", "a" * 64),
        ]
        for path, key, value in cases:
            with self.subTest(path=path, key=key):
                data = copy.deepcopy(valid)
                node = data
                for part in path:
                    node = node[part]
                node[key] = value
                self.assert_rejected(schema, project.load, data)

    def test_source_qualifiers_survive_creation_and_controls_have_typed_fields(self):
        schema = self.schema("build-pc98-text-toolchain", "text-manifest.schema.json")
        valid: Any = self.static_master()
        valid["adapter_version"] = "parser-1"
        valid["files"][0]["consumer"] = {"profile": "dialogue"}
        schema.validate(valid)
        self.assertEqual(text.create(valid, ROOT / "examples/static-interpreter"), valid)
        value: object
        for key, value in (("adapter_version", 1), ("adpater_id", "typo")):
            self.assert_rejected(schema, text.load, dict(valid, **{key: value}))
        for key, value in (("consumer", "menu"), ("consumre", {})):
            data = copy.deepcopy(valid)
            data["files"][0][key] = value
            self.assert_rejected(schema, text.load, data)
        for key, value in (("locked", 0), ("byte_limit", -1), ("scope", []), ("notes", False)):
            data = copy.deepcopy(valid)
            row = next(r for r in data["files"][0]["records"] if r["kind"] != "text")
            row[key] = value
            self.assert_rejected(schema, text.load, data)

    def test_runtime_keeps_semantic_checks_beyond_structural_validation(self):
        master = self.static_master()
        schema = self.schema("build-pc98-text-toolchain", "text-manifest.schema.json")
        for mutate in ("gap", "digest"):
            data = copy.deepcopy(master)
            if mutate == "gap":
                data["files"][0]["records"][0]["offset"] += 1
            else:
                data["files"][0]["sha256"] = "0" * 64
            schema.validate(data)
            with self.assertRaisesRegex(ValueError, "coverage"):
                text.validate(data)
        graph = project.create("test", "font")
        graph["stages"]["baseline"]["depends_on"] = ["release"]
        self.schema("build-pc98-release", "project-manifest.schema.json").validate(graph)
        with self.assertRaisesRegex(project.ManifestError, "cycle"):
            project.verify(graph, "unused.json")

    def test_creation_rejects_invalid_project_shapes_before_publication(self):
        with self.assertRaisesRegex(project.ManifestError, "stage name"):
            project.create("test", dependencies={"": []})
        with self.assertRaisesRegex(project.ManifestError, "local_retries"):
            project.create("test", run_options={"local_retries": -1})
        legacy: Any = project.create("test")
        legacy["format"] = project.LEGACY
        legacy["project"]["workfow"] = "font"
        project.validate_shape(legacy)
        with self.assertRaisesRegex(project.ManifestError, "workfow"):
            project.migrate(legacy, "unused.json")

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
        schema = self.schema("build-pc98-release", "project-manifest.schema.json")
        valid: Any = project.create("fixture", "font")
        valid["artifacts"]["input"] = dict(path="input.bin", bytes=1, sha256="a" * 64, sources=[], source_hashes={})
        cases = [valid]
        legacy_default = copy.deepcopy(valid)
        del legacy_default["project"]["workflow"]
        cases.append(legacy_default)
        value: object
        for field, value in [("stages", {}), ("project", None), ("artifacts", [])]:
            data = copy.deepcopy(valid)
            data[field] = value
            cases.append(data)
        data = copy.deepcopy(valid)
        del data["project"]["name"]
        cases.append(data)
        data = copy.deepcopy(valid)
        data["project"]["workflow"] = "misspelled"
        cases.append(data)
        invalid = copy.deepcopy(valid)
        invalid["stages"]["baseline"]["status"] = "typo"
        cases.append(invalid)
        invalid_fields: dict[str, Any] = {"bytes": -1, "sources": [3], "sha256": "f" * 63}
        for key, invalid_value in invalid_fields.items():
            invalid = copy.deepcopy(valid)
            invalid["artifacts"]["input"][key] = invalid_value
            cases.append(invalid)
        for data in cases:
            with self.subTest(data=data):
                try:
                    project.validate_shape(data)
                    accepted = True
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
        schema = self.schema("build-pc98-text-toolchain", "text-manifest.schema.json")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "text.bin").write_bytes(b"A")
            valid: Any = text.create(
                {
                    "adapter_id": "fixture",
                    "files": [
                        {
                            "file": "text.bin",
                            "records": [
                                {
                                    "id": "line",
                                    "kind": "text",
                                    "offset": 0,
                                    "length": 1,
                                    "raw_hex": "41",
                                    "original_text": "A",
                                }
                            ],
                        }
                    ],
                },
                root,
            )
            cases = [valid]
            legacy = copy.deepcopy(valid)
            del legacy["files"][0]["records"][0]["translation_second"]
            cases.append(legacy)
            for key in ("original_text", "translation_draft", "translation_final", "notes", "scope", "raw_hex"):
                data = copy.deepcopy(valid)
                del data["files"][0]["records"][0][key]
                cases.append(data)
            data = copy.deepcopy(valid)
            data["files"][0]["records"][0]["scope"] = "invalid"
            cases.append(data)
            data = copy.deepcopy(valid)
            data["adapter_id"] = "unknown"
            cases.append(data)
            data = copy.deepcopy(valid)
            data["files"][0]["records"][0]["translation_final"] = 17
            cases.append(data)
            for data in cases:
                with self.subTest(data=data):
                    try:
                        text.validate(data)
                        accepted = True
                    except ValueError:
                        accepted = False
                    self.assertEqual(schema.is_valid(data), accepted)
            self.assertTrue(schema.is_valid(valid))


if __name__ == "__main__":
    unittest.main()
