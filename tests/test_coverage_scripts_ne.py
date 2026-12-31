# SPDX-License-Identifier: GPL-2.0-only
"""Exercise NE audit and string boundaries with redistributable synthetic programs."""

import copy
import struct
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from helpers import SKILLS, cli, ne_fixture
from test_ne_tools import declaration, fixture

import ne_audit as audit
import ne_format as fmt
import ne_scan as scan
import ne_tool as command

Image = fmt.NEImage
Error = fmt.NEError


def words(data, *edits):
    b = bytearray(data)
    for address, value in edits:
        struct.pack_into("<H", b, address, value)
    return bytes(b)


class HeaderTables(unittest.TestCase):
    def test_header_padding_optional_tables_and_alignment(self):
        self.assertEqual(fmt.identify(b"not DOS")["kind"], "unknown")
        self.assertEqual(fmt.identify(b"MZ")["kind"], "dos-mz")
        raw = fixture()
        self.assertEqual(fmt.identify(words(raw, (0x80, 0x7878)))["kind"], "dos-mz")
        self.assertEqual(fmt.identify(words(raw, (0x18, 0x40)))["kind"], "ne")
        self.assertNotIn("ascii", fmt.name_value(b"\x80"))
        image = Image(words(raw, (0x9C, 0), (0x9E, 0), (0xA4, 0), (0x86, 0), (0x18, 0x40)))
        self.assertEqual(image.modules + image.entries + image.resources + image.segments, [])
        with self.assertRaisesRegex(Error, "table overlaps"):
            image.relative(1)
        for where, n, error in [
            (0xB2, 17, "segment alignment"),
            (0xF0, 17, "resource alignment"),
            (0x100, 1, "structural"),
            (0xC0, 0x0301, "absent segment"),
            (0x86, 5, "no terminator"),
        ]:
            with self.subTest(where=where), self.assertRaisesRegex(Error, error):
                Image(words(raw, (where, n)))
        with self.assertRaisesRegex(Error, "no terminator"):
            Image(words(ne_fixture(), (0xA0, 10)))

    def test_movable_entries_and_empty_ordinal_gaps(self):
        raw = bytearray(fixture())
        entries = bytes([2, 0, 1, 255, 1, 0xCD, 0x3F, 1, 0x12, 0, 0])
        raw[0xC0 : 0xC0 + len(entries)] = entries
        image = Image(words(raw, (0x86, len(entries))))
        self.assertEqual([(e["ordinal"], e["offset"], e["movable"]) for e in image.entries], [(3, 18, True)])

    def test_scan_encoding_and_ambiguous_code(self):
        for image, limits in [
            (Image(ne_fixture(os_type=1)), {}),
            (Image(fixture()), {"min_chars": 0}),
            (Image(fixture()), {"max_candidates": 0}),
        ]:
            with self.assertRaises(Error):
                scan.scan_native_strings(image, "cp932", **limits)
        self.assertEqual(scan._suffix(b"\xffok", "utf-8")[:2], (1, "ok"))
        self.assertEqual(scan._suffix(b"\xd0\xff", "utf-8")[-1], "no-decodable-printable-suffix")
        self.assertEqual(scan._suffix(b"\x00", "utf-8")[-1], "no-decodable-printable-suffix")
        # Stateful and ambiguous decoder behavior is rejected rather than guessed.
        for piece, tail, reason in [("X", "Y", "stateful-decoder-tail"), ("X", "", "ambiguous-decoder")]:
            with patch("codecs.getincrementaldecoder") as decoder:
                decoder.return_value.return_value.decode.side_effect = ["", piece, tail]
                self.assertIn(reason, scan._suffix(b"\x01a", "ascii")[-1])
        image = Image(fixture(links={0: b"CODE\0" + b"a\0" * 25}))
        image.resources[0]["file_offset"] = 0x400
        image.segments[1]["declared_bytes"] = len(image.data) - 0x600
        result = scan.scan_native_strings(image, "ascii")
        row = next(r for r in result["rows"] if r["original_text"] == "CODE")
        self.assertIn("overlapping-regions", row["ambiguities"])
        self.assertIn("code-bytes-can-resemble-text", row["ambiguities"])

    def test_stringtable_id_identity_capacity_and_edits(self):
        image = Image(fixture())
        for obj, encoding in [(image, ""), (Image(ne_fixture(block_id=4097)), "ascii")]:
            with self.assertRaises(Error):
                fmt.export_strings(obj, encoding)
        exported = fmt.export_strings(image, "ascii")
        for manifest in [{}, dict(exported, source_encoding=None), dict(exported, rows=[])]:
            with self.assertRaises(Error):
                fmt.rebuild_strings(image, manifest)
        for edit in [dict(translation=5), dict(clear=True, translation="hi")]:
            candidate = copy.deepcopy(exported)
            candidate["rows"][0].update(edit)
            with self.assertRaises(Error):
                fmt.rebuild_strings(image, candidate)
        with self.assertRaisesRegex(Error, "allocation"):
            fmt.rebuild_strings(image, exported, allocation="bad")
        far = Image(fixture() + bytes(65536 * 16))
        export = fmt.export_strings(far, "ascii")
        export["rows"][0]["translation"] = "a" * 180
        with self.assertRaisesRegex(Error, "u16"):
            fmt.rebuild_strings(far, export, allocation="append")

    def test_resource_cli_rejects_non_windows_and_alias(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "target"
            for os_type in (1, 2):
                source.write_bytes(ne_fixture(os_type=os_type))
                cli(
                    SKILLS / "build-pc98-ne-toolchain/scripts/ne_tool.py",
                    "extract-resources",
                    "--input",
                    source,
                    "--out-dir",
                    root,
                    expected=2,
                )
        self.assertTrue(callable(command.main))


class AuditRules(unittest.TestCase):
    def test_physical_aliases_unbacked_segment_and_os_relocations(self):
        image = Image(fixture())
        image.protected.append((0x401, 0x410))
        image.resources[0]["file_offset"] = 0x400
        reasons = {r["code"] for r in audit.layout_findings(image)}
        self.assertTrue({"segment-overlaps-resource", "segment-overlaps-metadata"} <= reasons)
        for segment in image.segments:
            segment["file_offset"] = None
        image.segments[0]["flags"] |= 0x100
        self.assertFalse(audit.audit_relocations(image)["ok"])
        with self.assertRaisesRegex(Error, "Windows NE"):
            audit.audit_relocations(Image(ne_fixture(os_type=1)))
        with self.assertRaisesRegex(Error, "OS fixup"):
            audit._target(image, dict(target_kind=3, target1=0, target2=0), 5, {}, {})

    def test_semantic_relocations_declared_with_canonical_values(self):
        target = dict(kind="internal-segment", segment=1, offset=8)
        semantic = dict(source_type=5, target=target, additive=False, addend_hex=None)
        audit._semantic(semantic)
        audit._semantic(dict(semantic, source_type=2, target=dict(target, offset=None)))
        audit._semantic(dict(semantic, additive=True, addend_hex="ff00"))
        invalid: list[dict[str, Any]] = [
            dict(source_type=99),
            dict(additive=1),
            dict(target=None),
            dict(target={}),
            dict(target=dict(target, segment=0)),
            dict(target=dict(target, offset=65536)),
            dict(source_type=2),
            dict(additive=True, addend_hex="1"),
            dict(additive=True, addend_hex="00"),
            dict(additive=True),
            dict(addend_hex="0000"),
            dict(target=dict(kind="import-name", module_raw_hex="00", name_raw_hex="aa")),
        ]
        for case in invalid:
            with self.subTest(case=case), self.assertRaises(Error):
                audit._semantic(dict(semantic, **case))

    def test_patch_ledger_headers_ranges_and_exact_diff_budget(self):
        data = fixture()
        image = Image(data)
        doc = declaration(data, data)
        bad_change = dict(segment=1, source_offset=0, before=None, after=None, reason="invalid")
        swapped = dict(offset=0, before_hex="4d", after_hex="", reason="non-EOF")
        for raw in [
            {},
            dict(doc, format="bogus"),
            dict(doc, relocation_changes={}),
            dict(doc, byte_changes=[swapped]),
            dict(doc, relocation_changes=[bad_change]),
            dict(doc, relocation_changes=[dict(bad_change, segment=0)]),
        ]:
            with self.assertRaises(Error):
                audit.audit_patch(image, image, raw)
        self.assertEqual(audit._difference_ranges(bytes(204), b"\1\0" * 102)["ranges_omitted"], 2)
