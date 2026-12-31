# SPDX-License-Identifier: GPL-2.0-only
"""Windows NE segment edits use only the hand-authored executable fixture."""

import json
import runpy
import struct
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from typing import Any
from unittest.mock import patch

from helpers import SKILLS, RuntimeCase, dump, ne_fixture, skill

NE = SKILLS / "build-pc98-ne-toolchain"
ext = skill(NE.name, "ne_extend")


def plan(data, *operations, **settings):
    return (
        dict(
            format=ext.FORMAT,
            source_sha256=ext.sha(data),
            segment=1,
            operations=list(operations),
            reason="fixture test",
        )
        | settings
    )


class SegmentGrowth(RuntimeCase):
    def test_original_segment_resources_and_aliases_survive(self):
        source = ne_fixture(aliases=True)
        before = ext.NEImage(source)
        operations = [
            ["mov", "ax", 0x1234],
            ["pushf"],
            ["popf"],
            ["call", 2],
            ["call_far", 1, 2],
            ["call_import", 1, 37],
            ["ret"],
        ]
        config = plan(source, *operations, hook=dict(op="jmp", offset=2, before_hex="90" * 4))
        raw, manifest, report = ext.extend(source, config)
        image = ext.NEImage(raw)
        at = image.segments[0]["file_offset"]
        self.assertEqual(at % 512, 0)
        self.assertEqual(raw[at + 2 : at + 6], b"\xe9\x0b\0\x90")
        self.assertEqual(raw[at + 16 : at + 35], bytes.fromhex("b834129c9de8eaff9affff00009affff0000c3"))
        self.assertEqual(raw[0xC8 : len(source)], source[0xC8:])
        self.assertEqual(before.resources, image.resources)
        self.assertEqual(before.entries, image.entries)
        self.assertTrue(ext.audit_patch(before, image, manifest)["ok"])
        self.assertEqual(report["relocation_change_count"], 2)
        self.assertEqual([site["source_offset"] for site in report["after_relocations"]["sites"]], [0, 25, 30])

    def test_data_extension_respects_reserved_allocation_and_64k_encoding(self):
        data = bytearray(ne_fixture())
        struct.pack_into("<HH", data, 0xC4, 1, 24)
        raw, _, result = ext.extend(data, plan(data, ["hex", "ff" * (65536 - 24)]))
        self.assertEqual(result["appended_at"], 24)
        self.assertEqual(raw[0xC2:0xC8], b"\0\0\1\0\0\0")
        offset = result["file_offset"]
        self.assertEqual(raw[offset + 16 : offset + 24], bytes(8))
        self.assertEqual(raw[offset + 24 :], b"\xff" * (65536 - 24))
        for operation in (["ret"], ["hex", "ab" * 65536]):
            with self.assertRaises(ext.NEError):
                ext.extend(data, plan(data, operation))

    def test_rejects_inactive_and_unsupported_edits(self):
        raw = ne_fixture()
        config: dict[str, Any]
        for config in (
            {},
            plan(raw),
            plan(raw, []),
            plan(raw, ["bad"]),
            plan(raw, ["hex", ""]),
            plan(raw, ["call", 100]),
            plan(raw, ["mov", "bx", -1]),
            plan(raw, ["call_far", 2, 0]),
            plan(raw, ["call_import", 1, 0]),
            plan(raw, ["call_import", 2, 1]),
            plan(raw, ["ret"], source_sha256="stale"),
            plan(raw, ["ret"], segment=0),
            plan(raw, ["ret"], reason=""),
            plan(raw, ["ret"], hook={}),
            plan(raw, ["ret"], hook=dict(op="jmp", offset=0, before_hex="ffffff")),
            plan(raw, ["ret"], hook=dict(op="call", offset=0, before_hex="ffff90")),
        ):
            with self.subTest(config=config), self.assertRaises(ext.NEError):
                ext.extend(raw, config)
        for at in (0x88, 0x8E, 0x9A):
            changed = bytearray(raw)
            changed[at] = 1
            with self.assertRaises(ext.NEError):
                ext.extend(changed, plan(changed, ["nop"]))
        with patch.object(ext, "audit_patch", return_value={"ok": False}):
            with self.assertRaisesRegex(ValueError, "final relocation"):
                ext.extend(raw, plan(raw, ["ret"]))

    def test_calls_to_other_segments_require_backed_instructions(self):
        image = ext.NEImage(ne_fixture())
        image.segments.append(dict(file_offset=0x600, flags=0, declared_bytes=4))
        code, _, _ = ext.assemble([["call_far", 2, 3]], 16, 1, image, False)
        self.assertEqual(code.hex(), "9affff0000")
        with self.assertRaisesRegex(ValueError, "exceeds target"):
            ext.assemble([["call_far", 2, 4]], 16, 1, image, False)
        image.segments[1]["flags"] = 1
        with self.assertRaisesRegex(ValueError, "backed code"):
            ext.assemble([["call_far", 2, 0]], 16, 1, image, False)

    def test_cli_staged_publication(self):
        raw = ne_fixture()
        source = self.root / "input.ne"
        source.write_bytes(raw)
        config = dump(self.root / "append.json", plan(raw, ["retf"]))
        for destination, status in ((self.root, 2), (self.root / "built", 0)):
            args = ["ne_extend", "--input", str(source), "--plan", str(config), "--out-dir", str(destination)]
            with (
                patch.object(sys, "argv", args),
                redirect_stderr(StringIO()),
                redirect_stdout(StringIO()),
                self.assertRaises(SystemExit) as result,
            ):
                runpy.run_path(ext.__file__, run_name="__main__")
            self.assertEqual(result.exception.code, status)
        report = json.loads((self.root / "built/audit.json").read_text("utf-8"))
        self.assertTrue(report["ok"])
        self.assertEqual(report["plan_sha256"], ext.sha(config.read_bytes()))
        self.assertEqual(source.read_bytes(), raw)
