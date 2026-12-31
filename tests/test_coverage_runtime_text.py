# SPDX-License-Identifier: GPL-2.0-only
"""Reject unstable source identities at all text and legacy exchange boundaries."""

import os
from copy import deepcopy
from typing import Any
from unittest.mock import patch

from helpers import RuntimeCase, dump, edit_csv, fixture, tm

from pc98_toolkit.errors import ToolkitError


class TextExchange(RuntimeCase):
    def setUp(self):
        super().setUp()
        self.data = fixture(self.root)
        self.view, self.controls, self.master = (self.root / name for name in ("view.csv", "ctl.json", "master.json"))
        self.entry = self.data["files"][0]
        self.row = self.entry["records"][1]

    def test_malformed_master(self):
        change: dict[str, Any]
        for change in (
            dict(format="bad"),
            dict(files=[]),
            dict(context=1),
            dict(translation_imports=[None]),
            dict(files=[{}]),
            dict(files=[dict(self.entry, size=True)]),
            dict(files=[self.entry] * 2),
        ):
            with self.assertRaises(ToolkitError):
                tm.validate(dict(self.data, **change))
        for change in (
            dict(raw_hex=""),
            dict(raw_hex="zz" * self.row["length"]),
            dict(parameters=[]),
            dict(speaker=1),
            dict(kind=""),
            dict(translation_second=None),
            dict(locked=0),
            dict(scope="empty", scope_reason="empty"),
        ):
            data = deepcopy(self.data)
            data["files"][0]["records"][1].update(change)
            with self.assertRaises(ToolkitError):
                tm.validate(data)
        (self.root / self.entry["file"]).write_bytes(b"diff")
        with self.assertRaisesRegex(ValueError, "original file differs"):
            tm.validate(self.data, self.root)

    def test_synthetic_inputs_fail_closed(self):
        from helpers import fixture_font, make_op_report

        with patch.object(os, "environ", dict(os.environ, PC98_TEST_FIXTURES=str(self.root))):
            with self.assertRaisesRegex(AssertionError, "licensed font"):
                fixture_font(self.root, multi=True)
        self.row["original_text"] = "does not decode from this fixture"
        with self.assertRaisesRegex(AssertionError, "original decoded text"):
            make_op_report(self.root, self.data)

    def test_source_boundary_and_parser_metadata(self):
        with patch.object(tm, "safe_relative", return_value="../escaped"):
            with self.assertRaisesRegex(ValueError, "escapes"):
                tm.source_file(self.root, "linked")
        for change in (dict(size=0), dict(sha256="f" * 64)):
            with self.assertRaisesRegex(ValueError, "declared source"):
                tm.create(dict(self.data, files=[dict(self.entry, **change)]), self.root)
        self.row["original_text"] = ""
        self.row.pop("scope")
        data = tm.create(self.data, self.root)
        self.assertEqual(dict(data["files"][0]["records"][1])["scope_reason"], "empty source")

    def test_views_check_width_sidecar_and_locked_rows(self):
        with self.assertRaisesRegex(ValueError, "distinct"):
            tm.export_views(self.data, self.view, self.view)
        self.view.write_text("id\nx\n", encoding="utf-8")
        for layout in ("full", "minimal"):
            with self.assertRaisesRegex(ValueError, "minimal CSV|complete fingerprinted"):
                tm.import_view(self.data, self.view, layout)
        self.view.write_text(",".join(tm.FIELDS) + "\nx\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "row width"):
            tm.import_view(self.data, self.view)
        tm.export_views(self.data, self.view, self.controls, "minimal")
        sidecar = tm.minimal_identity_path(self.view)
        identity = tm.read_json(sidecar)
        identity["records"] = []
        dump(sidecar, identity)
        with self.assertRaisesRegex(ValueError, "sidecar"):
            tm.import_view(self.data, self.view, "minimal")
        identity.pop("fingerprint")
        identity["fingerprint"] = tm.fingerprint(identity)
        dump(sidecar, identity)
        with self.assertRaisesRegex(ValueError, "identity set"):
            tm.import_view(self.data, self.view, "minimal")
        self.row["locked"] = True
        self.row.pop("translation_second")
        tm.export_views(self.data, self.view, self.controls)
        self.assertEqual(tm.import_view(self.data, self.view), self.data)
        edit_csv(self.view, lambda rows: rows[0].update(translation_final="new"))
        with self.assertRaisesRegex(ValueError, "locked"):
            tm.import_view(self.data, self.view)

    def test_override_layers_require_current_identity(self):
        item = dict(id=self.row["id"], translation_final="x", source_sha256="bad")
        for layer, msg in (
            ({}, "overrides list"),
            ([dict(item, id="other")], "unknown override"),
            ([item], "source fingerprint"),
        ):
            with self.assertRaisesRegex(ValueError, msg):
                tm.effective_records(self.data, [dump(self.root / "layer", layer)])

    def test_legacy_csv_errors(self):
        tm.export_views(self.data, self.view, self.controls)
        ctl = tm.read_json(self.controls)
        old = dict(self.data, format="pc98-stream-manifest-v1")

        def reject(spec, controls, error):
            with self.assertRaisesRegex(ValueError, error):
                tm.migrate(spec, self.view, controls, self.root)

        reject(self.data, ctl, "expected legacy")
        reject(old, dict(ctl, adapter_id="other"), "revisions")
        reject(old, dict(ctl, files=[]), "file set")
        reject(old, dict(ctl, files=[dict(ctl["files"][0], size=1)]), "source identity")
        edit_csv(self.view, lambda rows: rows[0].update(offset="3"))
        reject(old, ctl, "identity differs")
        edit_csv(self.view, lambda rows: (rows[0].update(offset="1"), rows.append(rows[0])))
        reject(old, ctl, "duplicate legacy")
        edit_csv(self.view, lambda rows: rows[1].update(id="unused"))
        reject(old, ctl, "unmatched")
        self.view.write_text("invalid\n", encoding="utf-8")
        reject(old, ctl, "missing required")

    def test_cli_roundtrip_and_protected_inputs(self):
        parser_data = dump(self.root / "records.json", self.data)

        def invoke(action, *args, invalid=False):
            return self.cli("text_manifest", action, *args, expected=2 if invalid else 0)

        create = ["--input", parser_data, "--source-root", self.root, "--out"]
        invoke("create", *create, parser_data, invalid=True)
        invoke("create", *create, self.root / self.entry["file"], invalid=True)
        invoke("create", *create, self.master)
        invoke("verify", "--manifest", self.master, "--source-root", self.root)
        views = ["--manifest", self.master, "--csv", self.view]
        invoke("export", *views, "--controls", self.view, invalid=True)
        invoke("export", *views, "--controls", self.controls)
        invoke("import", *views, "--out", self.view, invalid=True)
        invoke("import", *views, "--out", self.master)
        legacy = dump(self.root / "legacy", dict(self.data, format="pc98-stream-manifest-v1"))
        migration = [
            "--manifest",
            legacy,
            "--csv",
            self.view,
            "--controls",
            self.controls,
            "--source-root",
            self.root,
            "--out",
        ]
        invoke("migrate", *migration, legacy, invalid=True)
        invoke("migrate", *migration, self.root / "result")
        self.assertEqual(tm.load(self.root / "result")["format"], tm.FORMAT)


class ConsumerEvidence(RuntimeCase):
    def setUp(self):
        super().setUp()
        from helpers import make_op_report

        self.data = fixture(self.root)
        self.report = make_op_report(self.root, self.data)
        self.loaded = tm.read_json(self.report)
        self.master = self.root / "op-master.json"
        self.profile = self.root / "op-profile.json"
        self.rebuilt = self.root / "op-rebuilt"

    def test_binding_fingerprint_and_inventory(self):
        from pc98_toolkit import audit_ops as op

        source = self.root / "empty"
        source.write_bytes(b"")
        profile = tm.read_json(self.profile)
        change: dict[str, Any]
        for change, message in (
            (dict(format="bad"), "versioned"),
            (dict(op_spec={"path": "file"}), "SHA-256"),
            (dict(op_spec={"path": "empty", "sha256": tm.digest(b"")}), "must not be empty"),
            (dict(dependencies="unexpected"), "must be a list"),
            (dict(adapter_id="different"), "revision differs"),
            (dict(fixups={"unknown": []}), "outside"),
            (dict(rebuilt_paths={"unknown": "file"}), "unknown source"),
        ):
            with self.assertRaisesRegex(ValueError, message):
                op.audit(self.master, self.root, self.rebuilt, dump(self.profile, dict(profile, **change)))
        with self.assertRaisesRegex(ValueError, "cannot load"):
            op.load_factory(source)
        script = self.root / "bad_adapter.py"
        script.write_text("create_adapter = False\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "must expose"):
            op.load_factory(script)
        self.data["adapter_id"] = "new-revision"
        profile["adapter_id"] = "new-revision"
        result = op.audit(dump(self.master, self.data), self.root, self.rebuilt, dump(self.profile, profile))
        self.assertFalse(result["ok"])
        self.assertIn("adapter_id", str(result["files"][0]["problems"]))

    def test_parser_disagrees_with_master(self):
        from op_test_fixture import FixtureAdapter

        from pc98_toolkit import audit_ops as op

        entry = self.data["files"][0]
        tokens = FixtureAdapter("utf-8", "f0").parse((self.root / "F0.BIN").read_bytes())
        with self.assertRaisesRegex(ValueError, "count differs"):
            op.source_matches(entry, tokens[:-1])
        for change, message in (
            (dict(length=0), "coverage"),
            (dict(original_text="x"), "decoded"),
            (dict(name="x"), "opcode"),
            (dict(id="x"), "stable"),
            (dict(metadata={"id": "other"}), "metadata"),
        ):
            candidate = deepcopy(entry)
            candidate["records"][1].update(change)
            with self.assertRaisesRegex(ValueError, message):
                op.source_matches(candidate, tokens)

    def test_report_rejection_reasons(self):
        from pc98_toolkit import audit_ops as op

        def fails(reason, **fields):
            gate = op.validate_report(dump(self.report, dict(self.loaded, **fields)), self.data)
            self.assertFalse(gate["ok"])
            self.assertIn(reason, str(gate["problems"]))

        fails("header", format="bad")
        fails("body", inputs={})
        inputs = self.loaded["inputs"]
        files = self.loaded["files"]
        for role, message in (("", "requires a role"), ("original", "file name")):
            fails(message, inputs=[dict(inputs[0], role=role)])
        fails("file result", files=[None])
        fails("fingerprints or control", files=[dict(files[0], source_controls=None)])
        fails("profile and one manifest", inputs=[])
        fails("font map differs", font_map_sha256="bad")
        fails("checks are incomplete", files=[dict(files[0], ok=False)])
        fails("source/control", files=[dict(files[0], rebuilt_controls=1)])
        fails("stream input set", inputs=[i for i in inputs if i["role"] != "rebuilt"])
        fails("file/input fingerprints", files=[dict(files[0], rebuilt_sha256="0" * 64)])
        fails("incomplete or failed", checks={})
        fails("source/adapter", adapter_id="other")
        fails("override fingerprints", override_sha256=["bad"])

    def test_report_cli_relocatable_paths(self):
        from pc98_toolkit import audit_ops as op

        args = [
            "audit_ops",
            "--manifest",
            self.master,
            "--source-root",
            self.root,
            "--rebuilt-root",
            self.rebuilt,
            "--profile",
            self.profile,
            "--report",
        ]
        self.cli(*args, self.master, expected=2)
        self.cli(*args, self.report)
        self.assertTrue(op.load_report(self.report)["ok"])
        self.assertTrue(op.validate_project_report(self.report, self.data)["ok"])
