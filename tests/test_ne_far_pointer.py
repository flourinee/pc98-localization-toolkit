# SPDX-License-Identifier: GPL-2.0-only
import struct
import unittest

from test_coverage_runtime_ne import ext, plan
from test_coverage_runtime_x86 import plan as probe
from test_coverage_runtime_x86 import x86
from test_ne_tools import fixture


class ExplicitFarPointer(unittest.TestCase):
    def test_pointer_only_relocation(self):
        raw = bytearray(fixture())
        struct.pack_into("<H", raw, 0x8e, 0)  # A separate data segment, no automatic data.
        patched, manifest, report = ext.extend(raw, plan(raw, ["ptr_far", 1, 15], ["ptr_far", 2, 136],
                                                        ["hex", "ab"], segment=2))
        self.assertTrue(report["ok"])
        self.assertEqual([r["source_offset"] for r in manifest["relocation_changes"]], [128, 132])
        regions = x86.load(patched, probe(patched, "ne", entry=[1, 0]))[1]
        self.assertEqual(dict(regions)[0x20000][128:], bytes.fromhex("0f00 0800 8800 1000 ab"))
        for target in ([1, 128], [2, 132], [3, 0]):
            with self.assertRaises(ValueError):
                ext.extend(raw, plan(raw, ["ptr_far", *target], segment=2))
        with self.assertRaises(ValueError):
            ext.extend(raw, plan(raw, ["call_far", 2, 1]))
