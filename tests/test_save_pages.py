# SPDX-License-Identifier: GPL-2.0-only
"""Byte-level save compatibility for synthetic scripts with different layouts."""

import tempfile
import unittest
from pathlib import Path
from typing import Any

from disk_fixtures import fat_image
from helpers import skill
from test_relocation import DATA, SPEC, SpecAdapter, digest, load_spec, relocate

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.io import atomic_json, sha256_file
from pc98_toolkit.relocation import relocate_pages
from pc98_toolkit.saves import convert_save, load_save_maps, migrate


class SlotProtection(unittest.TestCase):
    def setUp(self):
        output, self.report = relocate(SpecAdapter(load_spec(SPEC)), DATA, {7: "LONG"})
        self.profile: dict[str, Any] = dict(
            header="41",
            new_header="42",
            source_sha256=digest(DATA),
            output_sha256=digest(output),
            size=8,
            fields=[
                dict(
                    pointer=dict(offset=2, width=2, signed=True, big=True),
                    sentinels=[0, 65535],
                    count_offset=1,
                    max_count=3,
                )
            ],
        )
        self.original = b"A\3\0\0\0\x0c\xff\xff"
        self.expected = b"B\3\0\0\0\x0e\xff\xff"

    def test_unsigned_empty_codes_and_byte_sums(self):
        self.assertEqual(convert_save(self.original, self.profile, self.report), self.expected)
        # 0x41 + 3 + 12 + 2 * 255 = 0x24E. The new header and address add 3.
        for mode, tail, updated in (
            ("sum8", b"\x4e", b"\x51"),
            ("sum16le", b"\x4e\x02", b"\x51\x02"),
            ("sum16be", b"\x02\x4e", b"\x02\x51"),
        ):
            profile = dict(self.profile, checksum=mode, size=8 + len(tail))
            self.assertEqual(convert_save(self.original + tail, profile, self.report), self.expected + updated)
            with self.assertRaisesRegex(ValueError, "checksum"):
                convert_save(self.original + updated, profile, self.report)
        for invalid in ({"checksum": "sum32"}, {"checksum": "sum8", "crc32_tail": True}):
            with self.assertRaisesRegex(ValueError, "checksum"):
                convert_save(self.original, dict(self.profile, **invalid), self.report)

    def test_reject_active_slot_collision_and_overlaps(self):
        stack = self.profile["fields"][0]
        for extras in (
            {"sentinels": [0, 14, 65535]},
            {"sentinels": [-1]},
            {"stride": 1},
            {"pointer": dict(offset=2, width=3)},
        ):
            with self.assertRaises(AdapterError):
                convert_save(self.original, dict(self.profile, fields=[dict(stack, **extras)]), self.report)
        for offset in (1, 2):
            other = dict(pointer=dict(offset=offset, width=1), sentinels=[0, 3])
            with self.assertRaisesRegex(ValueError, "overlap"):
                convert_save(self.original, dict(self.profile, fields=[stack, other]), self.report)


class PagedSaves(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.plan = self.root / "plan.json"
        self.script = self.root / "slot.sav"
        self.output = self.root / "converted"
        _, reports = relocate_pages(
            SpecAdapter(load_spec(SPEC)),
            {"A": DATA, "B": DATA},
            {"A:message:0": "LONG", "B:message:0": "Z"},
            {"A:call:0": "B"},
        )
        self.pages: dict[str, Any] = {}
        for page, report in enumerate(reports.values(), 1):
            table = self.root / (report["file"] + ".json")
            atomic_json(table, report)
            self.pages[str(page)] = dict(
                file=report["file"],
                relocation=table.name,
                map_sha256=sha256_file(table),
                source_sha256=report["source_sha256"],
                output_sha256=report["output_sha256"],
            )
        self.original = b"A\3\1\x0c\0\2\x0c\0\xfe\xff\xff\x0b\0"
        self.script.write_bytes(self.original)
        self.stack = dict(
            pointer=dict(offset=3, width=2),
            page_pointer=dict(offset=2, width=1),
            stride=3,
            count_offset=1,
            max_count=3,
            sentinels=[65535],
        )
        self.fixed = dict(pointer=dict(offset=11, width=2), page=1, return_after=True)
        self.profile = dict(header="41", size=len(self.original), fields=[self.stack, self.fixed])
        self.config: dict[str, Any] = dict(pages=self.pages, profile=self.profile, saves=["slot.sav"])

    def test_page_numbers_choose_independent_maps_and_empty_pages_stay_untouched(self):
        atomic_json(self.plan, self.config)
        result = migrate(self.plan, self.output)
        self.assertEqual(result["page_map_sha256"], {n: row["map_sha256"] for n, row in self.pages.items()})
        expected = b"A\3\1\x0e\0\2\x0b\0\xfe\xff\xff\x0d\0"
        self.assertEqual((self.output / "saves/slot.sav").read_bytes(), expected)
        self.assertEqual(self.script.read_bytes(), self.original)

    def test_reject_ambiguous_or_stale_pages_before_publishing(self):
        first, second = self.pages.values()
        invalid: dict[str, Any]
        for invalid in (
            {"pages": {}},
            {"pages": {"01": first}},
            {"relocation": "map.json"},
            {"pages": {"1": first}},
            {"pages": {"1": dict(first, file="B"), "2": second}},
            {"pages": {"1": dict(first, output_sha256="old"), "2": second}},
            {"pages": {"1": first, "2": dict(second, map_sha256="stale")}},
        ):
            atomic_json(self.plan, dict(self.config, **invalid))
            with self.assertRaises(AdapterError):
                migrate(self.plan, self.output)
            self.assertFalse(self.output.exists())

    def test_selector_validation(self):
        maps = load_save_maps(self.config, self.root.joinpath)
        for change in (
            dict(self.stack, page=1),
            dict(self.fixed, page=9),
            dict(self.stack, page_stride=-1),
            dict(self.stack, page_pointer=dict(offset=13, width=1)),
            dict(self.stack, page_pointer=dict(offset=3, width=1)),
            dict(self.stack, page_pointer=dict(offset=6, width=1)),
        ):
            with self.assertRaises(AdapterError):
                convert_save(self.original, dict(self.profile, fields=[change]), maps)

    def test_same_plan_schema_inside_a_fragmented_fat_file(self):
        disk = skill("build-pc98-disk-toolchain", "disk_saves")
        raw, facts = fat_image(kind="fdi")
        start = 4096 + facts["data_start"]
        image = bytearray(raw)
        image[start : start + len(self.original)] = self.original
        source = self.root / "game.fdi"
        source.write_bytes(image)
        config = dict(
            self.config, saves=["HELLO.TXT"], profile=dict(self.profile, size=519), image_sha256=digest(bytes(image))
        )
        atomic_json(self.plan, config)
        result = disk.disk_saves(source, self.output, plan=self.plan)
        self.assertTrue(result["readback"])
        self.assertEqual(set(result["page_map_sha256"]), {"1", "2"})
        image[start + 3] = 14
        image[start + 6] = 11
        image[start + 11] = 13
        self.assertEqual((self.output / "migrated.fdi").read_bytes(), bytes(image))
