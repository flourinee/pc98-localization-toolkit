# SPDX-License-Identifier: GPL-2.0-only
"""Exercise fragmented FAT file extraction and in-image return point migrations."""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from disk_fixtures import fat_image
from helpers import ROOT, cli, dump, skill

disk = skill("build-pc98-disk-toolchain", "disk_saves")
disk_formats = skill("build-pc98-disk-toolchain", "disk_formats")
from pc98_toolkit.errors import AdapterError
from pc98_toolkit.io import digest
from pc98_toolkit.relocation import relocate
from pc98_toolkit.static_adapter import SpecAdapter
from pc98_toolkit.static_op_spec import load_spec


class SaveImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.tmp / "results"
        example = ROOT / "examples/static-interpreter"
        adapter = SpecAdapter(load_spec(example / "op-spec.json"))
        data = (example / "SCENE.BIN").read_bytes()
        rebuilt, mapping = relocate(adapter, data, {7: "LONG"})
        table = dump(self.tmp / "mapping.json", mapping)
        self.plan = self.tmp / "plan.json"
        # The little endian pointer at file position 511 straddles clusters 2 and 4.
        self.profile = dict(
            header="41",
            new_header="42",
            size=519,
            fields=[dict(pointer=dict(offset=511, width=2))],
            source_sha256=digest(data),
            output_sha256=digest(rebuilt),
        )
        self.template = dict(
            saves=["HELLO.TXT"], profile=self.profile, relocation=table.name, map_sha256=digest(table.read_bytes())
        )

    def disk_input(self, kind):
        raw, facts = fat_image(kind=kind)
        first, second = 4096 + facts["data_start"], 4096 + facts["data_start"] + 2 * 512
        data = bytearray(raw)
        data[first + 511] = 12
        data[second] = 0
        source = self.tmp / ("game." + kind)
        source.write_bytes(data)
        before = bytes(data)
        dump(self.plan, dict(self.template, image_sha256=digest(before)))
        data[first] = ord("B")
        data[first + 511] = 14
        return source, before, bytes(data)

    def test_extract_names_are_dos_paths_not_host_paths(self):
        source, before, _ = self.disk_input("fdi")
        result = cli(
            disk.__file__, "--image", source, "--save", "sub/日本.txt", "--save", "EMPTY.DAT", "--out-dir", self.out
        )
        info = json.loads(result.stdout)
        self.assertEqual(info["image_sha256"], digest(before))
        self.assertEqual([(self.out / r["extracted"]).read_bytes() for r in info["saves"]], [b"JAPANE", b""])
        self.assertNotIn("output", info)
        config = Path(disk.__file__).parents[1] / "config/defaults.json"
        renamed = self.tmp / "renamed.img"
        renamed.write_bytes(before)
        cli(
            disk.__file__,
            "--image",
            renamed,
            "--save",
            "EMPTY.DAT",
            "--out-dir",
            self.tmp / "extract",
            "--config",
            config,
            "--image-format",
            "fdi",
        )
        self.assertEqual(source.read_bytes(), before)

    def test_fragmented_slots_preserve_every_unrelated_byte(self):
        for kind in ("hdi", "fdi"):
            source, before, expected = self.disk_input(kind)
            destination = self.out / kind
            result = cli(disk.__file__, "--image", source, "--plan", self.plan, "--out-dir", destination)
            report = json.loads(result.stdout)
            self.assertTrue(report["readback"])
            self.assertEqual(report, json.loads((destination / "disk-saves.json").read_bytes()))
            self.assertEqual((destination / report["output"]).read_bytes(), expected)
            self.assertEqual(digest(expected), report["output_sha256"])
            slot = (destination / report["saves"][0]["extracted"]).read_bytes()
            self.assertEqual(slot[511:513], b"\x0e\x00")
            self.assertEqual(digest(slot), report["saves"][0]["output_sha256"])
            with self.assertRaisesRegex(ValueError, "new output"):
                disk.disk_saves(source, destination, plan=self.plan)
            self.assertEqual(source.read_bytes(), before)

    def test_incomplete_migration_and_stale_sources_never_publish(self):
        source, before, _ = self.disk_input("fdi")
        good = json.loads(self.plan.read_bytes())
        changes: list[dict[str, Any]] = [
            dict(saves=["hello.txt", "HELLO.TXT"]),
            dict(saves=["SUB"]),
            dict(saves=["HELLO.TXT", "EMPTY.DAT"]),
            dict(saves=[]),
            dict(relocation="../map"),
            dict(image_sha256="0"),
            dict(map_sha256="0"),
            dict(profile=None),
        ]
        for change in changes:
            dump(self.plan, dict(good, **change))
            with self.subTest(change=change), self.assertRaises((disk_formats.DiskError, AdapterError)):
                disk.disk_saves(source, self.out, plan=self.plan)
            self.assertFalse(self.out.exists())
        dump(self.plan, good)
        with self.assertRaisesRegex(ValueError, "only the plan"):
            disk.disk_saves(source, self.out, plan=self.plan, saves=["HELLO.TXT"])
        cli(disk.__file__, "--image", source, "--plan", self.plan, "--out-dir", source, expected=2)
        self.assertEqual(source.read_bytes(), before)

    def test_staged_image_and_reopened_slots_are_verified_before_publish(self):
        source, before, _ = self.disk_input("hdi")
        image = disk.read_image(source)
        with patch.object(disk, "read_image", return_value=image), self.assertRaisesRegex(ValueError, "staged image"):
            disk.disk_saves(source, self.out, plan=self.plan)
        with (
            patch.object(disk, "open_volume", side_effect=[disk.open_volume(image), disk.open_volume(image)]),
            self.assertRaisesRegex(ValueError, "FAT readback"),
        ):
            disk.disk_saves(source, self.out, plan=self.plan)
        with patch.object(disk, "convert_save", return_value=b"bad"), self.assertRaisesRegex(ValueError, "resize"):
            disk.disk_saves(source, self.out, plan=self.plan)
        self.assertFalse(self.out.exists())
        self.assertEqual(source.read_bytes(), before)
