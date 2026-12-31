# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic, redistributable NE fixtures; never launches a target program."""

import copy
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "skills/build-pc98-ne-toolchain"
sys.path.insert(0, str(ROOT / "scripts"))
from ne_audit import MANIFEST_FORMAT, audit_patch, audit_relocations, load_patch_manifest, relocation_semantic
from ne_format import NEError, NEImage, export_strings, rebuild_strings, sha
from ne_scan import scan_native_strings


def fixture(
    records=(),
    links=None,
    data=b"\0",
    data_records=(),
    data_links=None,
    resource=None,
    resource_type=6,
    iterated=False,
    entry=True,
):
    """Two initialized segments, one optional resource, USER ordinal/name imports."""
    out = bytearray(0x900)
    out[:2] = b"MZ"
    struct.pack_into("<I", out, 0x3C, 0x80)
    out[0x80:0x82] = b"NE"
    header = {
        4: 0x40,
        6: 6 if entry else 1,
        14: 2,
        28: 2,
        30: 1,
        34: 0x50,
        36: 0x70,
        38: 0xA0,
        40: 0xB0,
        42: 0xB8,
        50: 4,
    }
    for offset, value in header.items():
        struct.pack_into("<H", out, 0x80 + offset, value)
    out[0x80 + 54] = 2
    out[0xC0:0xC6] = bytes([1, 1, 1, 0, 0, 0]) if entry else bytes(6)
    data_size = max(128, (len(data) + 15) // 16 * 16)
    if data_size > 0x180:
        raise ValueError("fixture data exceeds its reserved allocation")
    struct.pack_into("<4H", out, 0xD0, 0x40, 128, (0x100 if records else 0) | (8 if iterated else 0), 128)
    struct.pack_into("<4H", out, 0xD8, 0x60, data_size, 1 | (0x100 if data_records else 0), data_size)
    out[0x120:0x128] = b"\x04TEST\0\0\0"
    struct.pack_into("<H", out, 0x130, 1)
    out[0x138:0x143] = b"\0\x04USER\x04Name"
    struct.pack_into("<H", out, 0xF0, 4)
    if resource is None:
        resource = bytes([2]) + b"OK" + bytes(15)
    if len(resource) > 128:
        raise ValueError("fixture resource too long")
    struct.pack_into("<HHI", out, 0xF2, 0x8000 | resource_type, 1, 0)
    struct.pack_into("<6H", out, 0xFA, 0x80, 8, 0x30, 0x8001, 0, 0)
    out[0x800 : 0x800 + len(resource)] = resource
    out[0x400:0x480] = b"\x90" * 128
    out[0x600 : 0x600 + len(data)] = data
    for offset, value in (links or {}).items():
        if isinstance(value, int):
            struct.pack_into("<H", out, 0x400 + offset, value)
        else:
            out[0x400 + offset : 0x400 + offset + len(value)] = value
    for offset, value in (data_links or {}).items():
        struct.pack_into("<H", out, 0x600 + offset, value)
    for base, recs in [(0x480, records), (0x600 + data_size, data_records)]:
        if recs:
            struct.pack_into("<H", out, base, len(recs))
            for i, rec in enumerate(recs):
                struct.pack_into("<BBHHH", out, base + 2 + 8 * i, *rec)
    return bytes(out)


def declaration(before, after, relocations=False):
    """Test helper generating explicit byte expectations, not an approval workflow."""
    edits, i = [], 0
    while i < min(len(before), len(after)):
        if before[i] == after[i]:
            i += 1
            continue
        start = i
        while i < min(len(before), len(after)) and before[i] != after[i]:
            i += 1
        edits.append(
            {
                "offset": start,
                "before_hex": before[start:i].hex(),
                "after_hex": after[start:i].hex(),
                "reason": "synthetic expected change",
            }
        )
    if len(before) != len(after):
        at = min(len(before), len(after))
        edits.append(
            {
                "offset": at,
                "before_hex": before[at:].hex(),
                "after_hex": after[at:].hex(),
                "reason": "synthetic EOF extension",
            }
        )
    changes = []
    if relocations:
        a = {
            (s["segment"], s["source_offset"]): relocation_semantic(s)
            for s in audit_relocations(NEImage(before))["sites"]
        }
        b = {
            (s["segment"], s["source_offset"]): relocation_semantic(s)
            for s in audit_relocations(NEImage(after))["sites"]
        }
        changes = [
            {
                "segment": k[0],
                "source_offset": k[1],
                "before": a.get(k),
                "after": b.get(k),
                "reason": "synthetic expected target/addend change",
            }
            for k in sorted(a.keys() | b.keys())
            if a.get(k) != b.get(k)
        ]
    return {
        "format": MANIFEST_FORMAT,
        "source_sha256": sha(before),
        "patched_sha256": sha(after),
        "byte_changes": edits,
        "relocation_changes": changes,
    }


class StringCandidates(unittest.TestCase):
    def test_oversize_payloads_cannot_corrupt_adjacent_fixture_regions(self):
        with self.assertRaisesRegex(ValueError, "allocation"):
            fixture(data=bytes(385))
        with self.assertRaisesRegex(ValueError, "too long"):
            fixture(resource=bytes(129))

    def test_fullwidth_kana_newlines_and_long_string(self):
        text = "ＡＬＩＣＥ－ＳＯＦＴ　ＳＹＳＴＥＭ３\r\nﾃﾞﾊﾞｯｸﾞ起動します " + "確認" * 45
        raw = text.encode("cp932")
        report = scan_native_strings(NEImage(fixture(data=raw + b"\0")), "cp932")
        row = next(r for r in report["rows"] if r["file_offset"] == 0x600)
        self.assertEqual(row["original_text"], text)
        self.assertEqual(row["raw_hex"], raw.hex())
        self.assertEqual(row["terminator_file_offset"], 0x600 + len(raw))

    def test_invalid_prefix_has_explicit_ambiguity(self):
        raw = b"\x01\x81\x30\x01" + "起動します".encode("cp932") + b"\0"
        report = scan_native_strings(NEImage(fixture(data=raw)), "cp932")
        row = next(r for r in report["rows"] if r["region_id"] == "segment-2")
        self.assertEqual(row["file_offset"], 0x604)
        self.assertEqual(row["original_text"], "起動します")
        self.assertIn("nontext-or-invalid-prefix", row["ambiguities"])
        region = next(r for r in report["regions"] if r["id"] == "segment-2")
        self.assertEqual(region["findings"]["unclassified-prefix"]["bytes"], 4)

    def test_original_nonbijective_cp932_bytes_preserved(self):
        raw = bytes.fromhex("8790") + b"\0"
        report = scan_native_strings(NEImage(fixture(data=raw)), "cp932", min_chars=1)
        row = next(r for r in report["rows"] if r["file_offset"] == 0x600)
        self.assertEqual(row["raw_hex"], "8790")

    def test_never_borrows_terminator_from_next_region(self):
        data = b"\0" * 122 + "起動中".encode("cp932")
        resource = b"\0" * 122 + "確認中".encode("cp932")
        report = scan_native_strings(NEImage(fixture(data=data, resource=resource, resource_type=10)), "cp932")
        self.assertFalse(any(r["original_text"] in ("起動中", "確認中") for r in report["rows"]))
        for name in ("segment-2", "entry-000000fa"):
            region = next(r for r in report["regions"] if r["id"] == name)
            self.assertEqual(region["findings"]["unterminated-region-tail"]["bytes"], 6)

    def test_dangling_dbcs_unit_is_reported(self):
        report = scan_native_strings(NEImage(fixture(data="起動".encode("cp932") + b"\x82\0")), "cp932")
        region = next(r for r in report["regions"] if r["id"] == "segment-2")
        self.assertIn("incomplete-or-invalid-final-unit", region["findings"])

    def test_limit_and_iterated_regions_remain_incomplete(self):
        report = scan_native_strings(NEImage(fixture(data=b"One\0Two\0", iterated=True)), "cp932", max_candidates=1)
        self.assertFalse(report["scan_completed"])
        self.assertEqual(report["candidate_count"], 1)
        self.assertEqual({r["reason"] for r in report["skipped_regions"]}, {"iterated-segment", "candidate-limit"})

    def test_encoding_must_match_the_scanned_protocol(self):
        for encoding in (None, "utf-16", "iso2022_jp"):
            with self.subTest(encoding=encoding), self.assertRaises(NEError):
                scan_native_strings(NEImage(fixture()), encoding)


class Relocations(unittest.TestCase):
    def audit(self, records, links=None, **kwargs):
        return audit_relocations(NEImage(fixture(records, links, **kwargs)))

    def test_chain_expansion_and_all_segments(self):
        report = self.audit(
            [(3, 1, 16, 1, 7)], {16: 32, 32: 0xFFFF}, data_records=[(5, 2, 16, 1, 6)], data_links={16: 0xFFFF}
        )
        self.assertTrue(report["ok"], report)
        self.assertEqual([(r["segment"], r["source_offset"]) for r in report["sites"]], [(1, 16), (1, 32), (2, 16)])
        self.assertEqual(report["sites"][2]["target"]["name_raw_hex"], b"Name".hex())

    def test_additive_operand_is_not_a_chain(self):
        report = self.audit([(3, 5, 16, 1, 7)], {16: bytes.fromhex("34127856")})
        self.assertTrue(report["ok"])
        self.assertEqual(len(report["sites"]), 1)
        self.assertEqual(report["sites"][0]["addend_hex"], "34127856")

    def test_cycle(self):
        report = self.audit([(3, 1, 16, 1, 7)], {16: 32, 32: 16})
        self.assertFalse(report["ok"])
        self.assertEqual(report["errors"][0]["code"], "chain-cycle")

    def test_source_bounds_and_low_byte_link_width(self):
        for record in [(3, 1, 126, 1, 7), (0, 1, 127, 1, 7), (5, 1, 0xFFFF, 1, 7)]:
            with self.subTest(record=record):
                self.assertFalse(self.audit([record])["ok"])
        report = self.audit([(0, 5, 127, 1, 7)], {127: b"\x34"})
        self.assertTrue(report["ok"])
        self.assertEqual(report["sites"][0]["addend_hex"], "34")

    def test_duplicate_and_overlapping_sites(self):
        for offset in (16, 18):
            report = self.audit([(3, 1, 16, 1, 7), (5, 1, offset, 1, 8)], {16: 0xFFFF, offset: 0xFFFF})
            self.assertFalse(report["ok"])
            self.assertEqual(report["errors"][0]["code"], "duplicate-or-overlapping-source")

    def test_invalid_targets(self):
        for record in [
            (3, 1, 16, 2, 7),
            (3, 1, 16, 1, 0),
            (3, 2, 16, 1, 0xFFFE),
            (3, 2, 16, 1, 0),
            (3, 0, 16, 3, 0),
            (3, 0, 16, 2, 128),
            (3, 0, 16, 255, 2),
            (3, 0, 16, 0x101, 0),
        ]:
            with self.subTest(record=record):
                report = self.audit([record], {16: 0xFFFF})
                self.assertFalse(report["ok"])
                self.assertEqual(report["errors"][0]["code"], "invalid-target")

    def test_selector_offset_is_not_an_address_and_entry_is_resolved(self):
        report = self.audit([(2, 0, 16, 2, 0xFFFF), (3, 0, 32, 255, 1)], {16: 0xFFFF, 32: 0xFFFF})
        self.assertTrue(report["ok"])
        self.assertIsNone(report["sites"][0]["target"]["offset"])
        self.assertEqual(
            report["sites"][1]["target"], {"kind": "internal-entry", "ordinal": 1, "segment": 1, "offset": 0}
        )

    def test_unknown_and_iterated_are_not_success(self):
        for record in [(9, 1, 16, 1, 7), (3, 9, 16, 1, 7), (3, 3, 16, 1, 7)]:
            with self.subTest(record=record):
                report = self.audit([record], {16: 0xFFFF})
                self.assertFalse(report["ok"])
                self.assertTrue(report["unsupported"])
        self.assertFalse(self.audit([], iterated=True)["complete"])

    def test_physical_alias_is_explicitly_unsupported(self):
        data = bytearray(fixture())
        struct.pack_into("<H", data, 0xD8, 0x40)
        report = audit_relocations(NEImage(data))
        self.assertFalse(report["ok"])
        self.assertIn("overlapping-segments", [r["code"] for r in report["unsupported"]])


class PatchAudit(unittest.TestCase):
    def test_no_edit_identity_pass(self):
        data = fixture([(3, 1, 16, 1, 7)], {16: 0xFFFF})
        report = audit_patch(NEImage(data), NEImage(data), declaration(data, data))
        self.assertTrue(report["ok"])
        self.assertTrue(report["no_edit_identity"])

    def test_record_order_and_chain_order_are_semantically_equal(self):
        a = fixture([(3, 1, 16, 1, 7), (5, 1, 48, 1, 8)], {16: 32, 32: 0xFFFF, 48: 0xFFFF})
        b = fixture([(5, 1, 48, 1, 8), (3, 1, 32, 1, 7)], {32: 16, 16: 0xFFFF, 48: 0xFFFF})
        report = audit_patch(NEImage(a), NEImage(b), declaration(a, b))
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["relocation_change_count"], 0)

    def test_changed_target_needs_explicit_semantic_declaration(self):
        a = fixture([(3, 1, 16, 1, 7)], {16: 0xFFFF})
        b = fixture([(3, 1, 16, 1, 8)], {16: 0xFFFF})
        self.assertFalse(audit_patch(NEImage(a), NEImage(b), declaration(a, b))["ok"])
        report = audit_patch(NEImage(a), NEImage(b), declaration(a, b, relocations=True))
        self.assertTrue(report["ok"], report)

    def test_changed_addend_is_a_semantic_change(self):
        a = fixture([(5, 5, 16, 1, 7)], {16: 10})
        b = fixture([(5, 5, 16, 1, 7)], {16: 20})
        self.assertFalse(audit_patch(NEImage(a), NEImage(b), declaration(a, b))["ok"])
        self.assertTrue(audit_patch(NEImage(a), NEImage(b), declaration(a, b, True))["ok"])

    def test_undeclared_code_bytes_are_rejected(self):
        a = fixture()
        modified = bytearray(a)
        modified[0x444] = 0xC3
        b = bytes(modified)
        m = declaration(a, b)
        m["byte_changes"] = []
        report = audit_patch(NEImage(a), NEImage(b), m)
        self.assertFalse(report["ok"])
        self.assertIn("undeclared-byte-changes", report["errors"])
        self.assertEqual(report["undeclared_bytes"]["ranges"], [{"offset": 0x444, "bytes": 1}])

    def test_invalid_manifest_and_preimages(self):
        a = fixture()
        modified = bytearray(a)
        modified[0x444] = 0xC3
        b = bytes(modified)
        good = declaration(a, b)
        mutations = []
        m = copy.deepcopy(good)
        m["source_sha256"] = "0" * 64
        mutations.append(m)
        m = copy.deepcopy(good)
        m["byte_changes"][0]["before_hex"] = "00"
        mutations.append(m)
        m = copy.deepcopy(good)
        m["byte_changes"] *= 2
        mutations.append(m)
        m = copy.deepcopy(good)
        m["byte_changes"][0]["offset"] = True
        mutations.append(m)
        m = copy.deepcopy(good)
        m["byte_changes"][0]["reason"] = ""
        mutations.append(m)
        for m in mutations:
            with self.subTest(manifest=m), self.assertRaises(NEError):
                audit_patch(NEImage(a), NEImage(b), m)
        with self.assertRaises(json.JSONDecodeError):
            load_patch_manifest("{invalid")

    def test_eof_append_and_original_resource_rebuild(self):
        a = fixture()
        image = NEImage(a)
        strings = export_strings(image, "cp932")
        no_edit, report = rebuild_strings(image, strings)
        self.assertEqual(no_edit, a)
        self.assertTrue(report["no_edit_identity"])
        strings["rows"][0]["translation"] = "A" * 200
        b, _ = rebuild_strings(image, strings, allocation="append")
        self.assertGreater(len(b), len(a))
        self.assertTrue(audit_patch(image, NEImage(b), declaration(a, b))["ok"])
        self.assertEqual(export_strings(NEImage(b), "cp932")["rows"][0]["original_text"], "A" * 200)

    def test_malformed_relocations_never_pass_even_without_byte_changes(self):
        a = fixture([(3, 1, 16, 2, 7)], {16: 0xFFFF})
        self.assertFalse(audit_patch(NEImage(a), NEImage(a), declaration(a, a))["ok"])


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ne tools ")
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.input = self.work / "原文.EXE"
        self.input.write_bytes(fixture(data="起動　確認".encode("cp932") + b"\0"))
        self.baseline = self.input.read_bytes()

    def run_tool(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/ne_tool.py"), *map(str, args)],
            capture_output=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(self.input.read_bytes(), self.baseline)
        return result

    def test_old_four_commands(self):
        self.run_tool("inspect", "--input", self.input, "--output", self.work / "info.json")
        self.run_tool("extract-resources", "--input", self.input, "--out-dir", self.work / "resources")
        self.run_tool(
            "export-strings", "--input", self.input, "--encoding", "cp932", "--output", self.work / "strings.json"
        )
        self.run_tool(
            "rebuild-strings",
            "--input",
            self.input,
            "--manifest",
            self.work / "strings.json",
            "--output",
            self.work / "roundtrip.exe",
        )
        self.assertEqual((self.work / "roundtrip.exe").read_bytes(), self.baseline)
        self.assertEqual((self.work / "resources/resource-00000.bin").read_bytes(), self.baseline[0x800:0x880])

    def test_new_commands_and_input_protection(self):
        self.run_tool(
            "scan-native-strings", "--input", self.input, "--encoding", "cp932", "--output", self.work / "scan.json"
        )
        self.run_tool("audit-relocations", "--input", self.input, "--output", self.work / "relocs.json")
        manifest = self.work / "patch.json"
        manifest.write_text(json.dumps(declaration(self.baseline, self.baseline)))
        self.run_tool(
            "audit-patch",
            "--input",
            self.input,
            "--patched",
            self.input,
            "--manifest",
            manifest,
            "--output",
            self.work / "audit.json",
        )
        self.run_tool(
            "audit-patch",
            "--input",
            self.input,
            "--patched",
            self.input,
            "--manifest",
            manifest,
            "--output",
            manifest,
            code=2,
        )
        self.run_tool("audit-relocations", "--input", self.input, "--output", self.work / "relocs.json", code=0)
        self.run_tool("scan-native-strings", "--input", self.input, "--output", self.work / "no-encoding.json", code=2)
        self.assertFalse((self.work / "no-encoding.json").exists())

    def test_failure_report_and_bound(self):
        bad = self.work / "bad.exe"
        bad.write_bytes(fixture([(3, 1, 16, 2, 7)], {16: 0xFFFF}))
        self.run_tool("audit-relocations", "--input", bad, "--output", self.work / "invalid.json", code=1)
        self.assertFalse(json.loads((self.work / "invalid.json").read_text())["ok"])
        self.run_tool(
            "inspect", "--input", self.input, "--output", self.work / "too-large.json", "--max-file-bytes", "64", code=2
        )

    def test_configured_offline_commands(self):
        config = self.work / "options.json"
        config.write_text(
            json.dumps(
                {
                    "format": "pc98-skill-options-v1",
                    "skill": "build-pc98-ne-toolchain",
                    "options": {"allow_runtime_checks": False, "source_encoding": "cp932"},
                    "context": {},
                }
            )
        )
        for command in ("scan-native-strings", "audit-relocations"):
            self.run_tool(
                command, "--input", self.input, "--output", self.work / (command + ".json"), "--config", config
            )
        manifest = self.work / "patch.json"
        manifest.write_text(json.dumps(declaration(self.baseline, self.baseline)))
        self.run_tool(
            "audit-patch",
            "--input",
            self.input,
            "--patched",
            self.input,
            "--manifest",
            manifest,
            "--output",
            self.work / "audit.json",
            "--config",
            config,
        )
        self.run_tool(
            "scan-native-strings",
            "--input",
            self.input,
            "--output",
            self.work / "preview.json",
            "--config",
            config,
            "--show-options",
        )
        self.assertFalse((self.work / "preview.json").exists())

    def test_legacy_sparse_configuration_still_resolves(self):
        config = self.work / "old-options.json"
        config.write_text(
            json.dumps(
                {
                    "format": "pc98-skill-options-v1",
                    "skill": "build-pc98-ne-toolchain",
                    "options": {"allow_runtime_checks": False},
                    "context": {},
                }
            )
        )
        result = self.run_tool(
            "inspect",
            "--input",
            self.input,
            "--output",
            self.work / "preview.json",
            "--config",
            config,
            "--show-options",
        )
        shown = json.loads(result.stdout)
        self.assertEqual(shown["effective"]["options"]["max_file_bytes"], 67108864)
        self.assertFalse((self.work / "preview.json").exists())


if __name__ == "__main__":
    unittest.main()
