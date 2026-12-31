# SPDX-License-Identifier: GPL-2.0-only
"""Keep text-tool CLI behavior and the original source bytes in sync."""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from PIL import Image

from helpers import ROOT, SKILLS, cli, context, dump, fixture, images, skill, term_data, terms, tm, tool

from pc98_toolkit.errors import AdapterError

TEXT = SKILLS / "build-pc98-text-toolchain/scripts"
TRANSLATE = SKILLS / "translate-pc98-text/scripts"
DEBUG = SKILLS / "debug-pc98-dosbox-x/scripts"
RELEASE = SKILLS / "build-pc98-release/scripts"
example = tool(ROOT / "examples/minimal-project", "adapter")
text = skill("build-pc98-text-toolchain", "pc98_text_tool")
address = skill("ida-mcp-reverse", "pc98_address")
vram = skill("debug-pc98-dosbox-x", "compare_vram")


class TextBoundaries(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.csv = self.root / "fixture.csv"
        self.report = self.root / "report.json"
        self.src = self.root / "file.bin"
        self.header = "file,offset,length,raw_hex,original_text,translation_final,id\n"
        self.row = "file.bin,0,2,4142,AB,ABC,first\n"

    def test_csv_boundary_checks_and_source_bytes(self):
        for rows, err in [
            ("x\n", "missing required"),
            (self.header + "file.bin\n", "width"),
            (self.header + self.row.replace(",0,", ",bad,"), "offset"),
            (self.header + self.row.replace("4142", "G2"), "invalid hex"),
            (self.header + self.row.replace("4142", "42"), "length"),
            (self.header + self.row * 2, "duplicate"),
            (self.header + self.row + self.row.replace("first", "second"), "overlapping"),
        ]:
            self.csv.write_text(rows)
            with self.subTest(err=err), self.assertRaisesRegex(text.ToolError, err):
                text.load_rows(self.csv)
        self.csv.write_text(self.header + self.row + "file.bin,0x2,1,43,C,,\n")
        loaded = text.load_rows(self.csv)
        with self.assertRaisesRegex(text.ToolError, "does not exist"):
            text.verify_source(loaded, self.root)
        self.src.write_bytes(b"AA")
        with self.assertRaisesRegex(text.ToolError, "disagree"):
            text.verify_source(loaded, self.root)
        self.src.write_bytes(b"ABC")
        self.assertEqual(text.verify_source(loaded, self.root), 2)
        with self.assertRaisesRegex(text.ToolError, "no requested"):
            text.selected_text(loaded[0], "absent")
        cmd = TEXT / "pc98_text_tool.py"
        cli(cmd, "validate", "--csv", self.csv, "--source-root", self.root, "--report", self.report)
        self.assertEqual(json.loads(self.report.read_text("utf8"))["source_spans_verified"], 2)
        cli(cmd, "validate", "--csv", self.csv)
        cli(cmd, "audit", "--csv", self.csv, "--reserved-hex", "41", expected=1)
        cli(cmd, "audit", "--csv", self.csv, "--reserved-hex", "fa")
        cli(cmd, "audit", "--csv", self.csv, "--field", "unknown", expected=2)

    def test_reserved_codes_and_misaligned_collisions(self):
        for bad in ["invalid", [2], [""]]:
            with self.assertRaises(text.ToolError):
                text.load_reserved([], dump(self.report, bad))
        seq = ["30", {"hex": "40", "name": "wait"}]
        reserved = text.load_reserved(["30"], dump(self.report, dict(reserved_sequences=seq)))
        self.assertEqual(reserved, [("command-line:30", b"0"), ("wait", b"@")])
        warnings = text.collision_messages(b"0\x81@", [b"0", b"\x81@"], reserved)
        self.assertIn("text boundary", warnings[0])
        self.assertIn("inside encoded unit", warnings[1])

    def test_synthetic_adapter_rejects_truncation_and_invalid_fixups(self):
        adapter = example.SyntheticAdapter()
        head = b"PX98\x06\x00"
        for data in [b"bad", head + b"\x10", head + b"\xff", head + b"\x01\x08\x00AB"]:
            with self.assertRaises(AdapterError):
                adapter.parse(data)
        obj = head + b"\0"
        before = adapter.parse(obj)[0]
        for line in ["A\0B", "中" * 34]:
            with self.assertRaises(AdapterError):
                adapter.encode_text(line, before)
        with self.assertRaises(AdapterError):
            adapter.finalize(b"", bytes(65536), [])
        for token in [adapter.parse(obj)[1], before]:
            with self.assertRaises(AdapterError):
                adapter.validate_fixup(obj, obj + b"\x01", before, token, None)

    def test_glossary_errors_and_exceptions(self):
        src = term_data()
        original = src["terms"][0]
        forms: list[dict[str, Any]] = [
            dict(id=""),
            dict(status="x"),
            dict(source=""),
            dict(form="wrong"),
            dict(approved_translation=""),
            dict(scope={"bad": []}),
            dict(exceptions=[{"id": "alpha"}]),
        ]
        for change in forms:
            with self.assertRaises(ValueError):
                terms.validate_terms(dict(src, terms=[dict(original, **change)]))
        for invalid in [{}, dict(src, terms=None)]:
            with self.assertRaises(ValueError):
                terms.validate_terms(invalid)
        one = dict(original, exceptions=[{"id": "row", "reason": "nickname"}])
        two = dict(original, id="second", approved_translation="C")
        record = dict(id="row", original_text=original["source"], effective_text="C")
        rows = [record, dict(record, scope="empty")]
        report = terms.audit_terms(dict(src, terms=[one, two]), rows)
        self.assertFalse(report["integrity_ok"])
        self.assertEqual(report["review_candidates"], [])
        self.assertTrue(
            terms.audit_terms(dict(src, terms=[dict(one, form="full")]), [dict(record, name_form="short")])["ok"]
        )
        self.assertTrue(terms.audit_terms(dict(src, terms=[dict(one, scope={"ids": ["other"]})]), rows)["ok"])

    def test_cli_glossary_and_shared_views_are_input_protected(self):
        master = fixture(self.root, ["Alpha", "untouched"])
        rec = [r for _, r in tm.text_records(master)]
        rec[0]["translation_final"] = "Beta"
        rec[1]["scope"] = "resource_key"
        rec[1]["scope_reason"] = "internal label"
        self.assertEqual(len(context.prepare(master)["batches"]), 1)
        path = dump(self.root / "master.json", master)
        glossary = dump(self.root / "terms.json", term_data())
        cmd = TRANSLATE / "terminology.py"
        args = ["--terminology", glossary, "--manifest", path]
        cli(cmd, *args, "--report", self.report)
        cli(cmd, *args, "--report", path, expected=2)
        cli(TRANSLATE / "prepare_full_context.py", *args, "--out", glossary, expected=2)
        cli(TRANSLATE / "prepare_context.py", "--manifest", path, "--out", path, expected=2)
        cli(
            TEXT / "export_stream_records.py",
            "--input",
            path,
            "--manifest",
            path,
            "--source-root",
            self.root,
            "--controls",
            self.report,
            "--text-csv",
            self.csv,
            "--csv-layout",
            "minimal",
            expected=2,
        )

    def test_mapping_and_verification_tools(self):
        mapping = dict(file_offset=20, runtime_segment=0xFFFF, size=32)
        cmd = Path(address.__file__)
        args = ["file-from-map", "--map", self.src, "--segment", "0", "--offset", "1"]
        invalid: list[Any] = [{}, {"segments": [{}]}]
        for data in invalid:
            dump(self.src, data)
            cli(cmd, *args, expected=2)
        dump(self.src, {"segments": [mapping]})
        self.assertEqual(json.loads(cli(cmd, *args, "--a20-mask").stdout)["matches"][0]["file_offset"], "0x25")
        cli(cmd, *args, expected=1)
        cli(cmd, "verify-hash", "--file", self.src, "--expected", address.sha256(self.src).lower())
        cli(cmd, "verify-hash", "--file", self.src, "--expected", "0", expected=1)
        self.csv.write_bytes(b"changed")
        compare = DEBUG / "compare_binary_regions.py"
        cli(compare, self.src, self.csv, "--start", "-1", expected=2)
        output = cli(compare, self.src, self.csv, "--json", expected=1)
        self.assertFalse(json.loads(output.stdout)["identical"])

    def test_storage_checks_and_compatibility_facades(self):
        cli(RELEASE / "project_vcs.py", "init", "--project-root", self.root, "--no-enabled")
        cli(TEXT / "engine_adapter.py", "self-test")
        before, after = self.root / "original", self.root / "updated"
        before.mkdir()
        after.mkdir()
        (after / "data").write_bytes(b"12")
        cmd = RELEASE / "audit_capacity.py"
        args = ["--original-root", before, "--rebuilt-root", after]
        cli(cmd, *args, "--capacity-bytes", "1", "--report", self.report, expected=1)
        self.assertEqual(len(json.loads(self.report.read_text("utf8"))["problems"]), 2)
        cli(cmd, *args, "--fixed-overhead", "-1", expected=2)
        capacity = skill("build-pc98-release", "audit_capacity")
        with self.assertRaises(ValueError):
            capacity.inventory(self.src)

    def test_palette_and_transparency_contract(self):
        rgb = bytes(range(48))
        self.assertEqual(vram.palette_rgb(rgb, "rgb8-interleaved"), rgb)
        for raw, fmt in [(b"", "rgb8-interleaved"), (rgb, "other")]:
            with self.assertRaises(ValueError):
                vram.palette_rgb(raw, fmt)
        self.assertIsNotNone(vram.difference(bytes(640 * 400), bytes(640 * 400)))
        image = self.root / "input.png"
        Image.new("RGB", (1, 1)).save(image)
        with self.assertRaises(ValueError):
            images.load_frame(image)
        frame = MagicMock(mode="P", width=1, height=1)
        frame.__enter__.return_value = frame
        frame.tobytes.return_value = bytes([0])
        with patch.object(Image, "open", return_value=frame):
            for palette, alpha in [([], None), ([0, 1, 2], b"\x00\x00"), ([0, 1, 2], 1.2)]:
                frame.getpalette.return_value = palette
                frame.info = {"transparency": alpha}
                with self.assertRaises(ValueError):
                    images.load_frame(image)
            frame.info = {"transparency": b"\x00"}
            self.assertIsNotNone(images.load_frame(image))
        cli(images.__file__, image, image, "--out-dir", self.root, expected=2)
