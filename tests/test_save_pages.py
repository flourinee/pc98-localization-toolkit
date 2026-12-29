# SPDX-License-Identifier: GPL-2.0-only
"""Byte-level save compatibility for synthetic scripts with different layouts."""
from typing import Any
import unittest

from test_relocation import DATA, SPEC, SpecAdapter, digest, load_spec, relocate
from pc98_toolkit.saves import convert_save


class SlotProtection(unittest.TestCase):
    def setUp(self):
        output, self.report = relocate(SpecAdapter(load_spec(SPEC)), DATA, {7: "LONG"})
        self.profile: dict[str, Any] = dict(header="41", new_header="42", source_sha256=digest(DATA),
                                           output_sha256=digest(output), size=8,
                                           fields=[dict(pointer=dict(offset=2, width=2, signed=True, big=True),
                                                        sentinels=[0, 65535], count_offset=1, max_count=3)])
        self.original = b"A\3\0\0\0\x0c\xff\xff"
        self.expected = b"B\3\0\0\0\x0e\xff\xff"

    def test_unsigned_empty_codes_and_byte_sums(self):
        self.assertEqual(convert_save(self.original, self.profile, self.report), self.expected)
        # 0x41 + 3 + 12 + 2 * 255 = 0x24E. The new header and address add 3.
        for mode, tail, updated in (("sum8", b"\x4e", b"\x51"),
                                    ("sum16le", b"\x4e\x02", b"\x51\x02"),
                                    ("sum16be", b"\x02\x4e", b"\x02\x51")):
            profile = dict(self.profile, checksum=mode, size=8 + len(tail))
            self.assertEqual(convert_save(self.original + tail, profile, self.report), self.expected + updated)
            with self.assertRaisesRegex(ValueError, "checksum"):
                convert_save(self.original + updated, profile, self.report)
        for invalid in ({"checksum": "sum32"}, {"checksum": "sum8", "crc32_tail": True}):
            with self.assertRaisesRegex(ValueError, "checksum"):
                convert_save(self.original, dict(self.profile, **invalid), self.report)

    def test_reject_active_slot_collision_and_overlaps(self):
        stack = self.profile["fields"][0]
        for extras in ({"sentinels": [0, 14, 65535]}, {"sentinels": [-1]}, {"stride": 1},
                       {"pointer": dict(offset=2, width=3)}):
            with self.assertRaises(ValueError):
                convert_save(self.original, dict(self.profile, fields=[dict(stack, **extras)]), self.report)
        for offset in (1, 2):
            other = dict(pointer=dict(offset=offset, width=1), sentinels=[0, 3])
            with self.assertRaisesRegex(ValueError, "overlap"):
                convert_save(self.original, dict(self.profile, fields=[stack, other]), self.report)
