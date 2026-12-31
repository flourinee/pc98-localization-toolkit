# SPDX-License-Identifier: GPL-2.0-only
"""Exercise HDI growth with synthetic disks and an independent read-only FAT parser."""

import json
import struct
import tempfile
import unittest
from pathlib import Path

from pyfatfs.PyFat import PyFat

from disk_fixtures import fat_image
from helpers import skill

disk = skill("build-pc98-disk-toolchain", "pc98_disk")
from disk_formats import DiskError, parse_image, sha

from helpers import ROOT, cli, dump, options


class HdiGrowthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-hdi-growth-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def test_padding_never_allocates_reserved_numbers(self):
        for bits in (12, 16):
            with self.subTest(bits=bits):
                image, fs, _ = self.prepare(bits=bits)
                request = dict(
                    needs_growth=True, required_usable_clusters=fs.reserved_value - 2, root_entries=fs.root_count
                )
                _, grown, _ = disk.grow_to_fit(image, fs, request, 512 * 1024 * 1024)
                self.assertEqual(grown.cluster_count, fs.reserved_value - 2)
                request["required_usable_clusters"] += 1
                with self.assertRaises(DiskError):
                    disk.grow_to_fit(image, fs, request, 512 * 1024 * 1024)

    def prepare(self, **kwargs):
        raw, facts = fat_image(kind="hdi", **kwargs)
        image = parse_image(raw, "hdi")
        fs = disk.open_volume(image, partition_end_mode="cylinder-exclusive")
        return image, fs, facts

    def pack(self, image, fs, workspace, output, **kwargs):
        report = disk.pack(
            image, fs, workspace, output, allocation_policy="resize-chain", capacity_policy="grow-hdi", **kwargs
        )
        grown = parse_image((output / "rebuilt.hdi").read_bytes(), "hdi")
        final = disk.FatVolume(grown.disk, report["volume"], fs.encoding)
        return report, grown, final

    def independent_readback(self, image, fs, expected):
        # Do not use production offsets/cluster decoding for the independent reader.
        path = self.root / "independent-fat.img"
        path.write_bytes(image.disk[fs.offset : fs.offset + fs.total_bytes])
        before = path.read_bytes()
        reader = PyFat(encoding="cp932", lazy_load=False)
        reader.open(str(path), read_only=True)
        try:
            for name, content in expected.items():
                entry = reader.root_dir.get_entry(name)
                data = (
                    b""
                    if not entry.filesize
                    else b"".join(
                        reader.read_cluster_contents(c) for c in reader.get_cluster_chain(entry.get_cluster())
                    )[: entry.filesize]
                )
                self.assertEqual(data, content, name)
        finally:
            reader.close()
        self.assertEqual(path.read_bytes(), before)

    def test_fat16_growth_relocates_tables_and_preserves_original_files_and_clusters(self):
        image, fs, facts = self.prepare(bits=16, declared_includes_header=True)
        before = bytes(fs.data)
        work = self.root / "work"
        disk.extract(image, fs, work)
        content = b"G" * ((fs.info()["free_clusters"] + 350) * fs.cluster_bytes + 17)
        (work / "files/HELLO.TXT").write_bytes(content)
        report, grown, final = self.pack(image, fs, work, self.root / "output")
        self.assertTrue(report["growth"]["changed"])
        growth = json.loads((self.root / "output/report.json").read_text("utf-8"))["growth"]
        self.assertEqual(growth, report["growth"])
        self.assertTrue(growth["cluster_numbers_preserved"])
        self.assertTrue(growth["physical_addresses_changed"])
        self.assertTrue(growth["cluster_data_moved"])
        self.assertEqual(growth["moved_regions"], ["root-directory", "existing-data-clusters"])
        data = next(row for row in growth["relocations"] if row["region"] == "existing-data-clusters")
        self.assertEqual((data["source_lba"], data["target_lba"]), (213, 215))
        self.assertGreater(grown.disk_size, image.disk_size)
        self.assertGreater(final.fat_bytes, fs.fat_bytes)
        self.assertEqual(grown.declared_size, grown.disk_size + grown.header_size)
        self.assertEqual(grown.trailer, image.trailer)
        self.assertEqual(bytes(fs.data), before)
        self.assertEqual(final.find("HELLO.TXT")["clusters"][:2], [2, 4])
        self.assertEqual(final.get_fat(7), fs.get_fat(7))
        self.assertEqual(
            final.data[final.cluster_offset(7) : final.cluster_offset(7) + final.cluster_bytes],
            fs.data[fs.cluster_offset(7) : fs.cluster_offset(7) + fs.cluster_bytes],
        )
        self.independent_readback(grown, final, {**facts["files"], "HELLO.TXT": content})
        _, again, _ = self.pack(image, fs, work, self.root / "repeat")
        self.assertEqual(grown.raw, again.raw)

    def test_no_edit_and_changes_that_fit_do_not_expand_the_image(self):
        image, fs, facts = self.prepare(bits=16)
        work = self.root / "work"
        disk.extract(image, fs, work)
        report, grown, _ = self.pack(image, fs, work, self.root / "roundtrip", no_edit=True)
        self.assertFalse(report["growth"]["changed"])
        self.assertFalse(report["growth"]["physical_addresses_changed"])
        self.assertFalse(report["growth"]["cluster_data_moved"])
        self.assertEqual(report["growth"]["moved_regions"], [])
        self.assertEqual(grown.raw, image.raw)
        (work / "files/HELLO.TXT").write_bytes(b"tiny")
        report, grown, final = self.pack(image, fs, work, self.root / "small")
        self.assertFalse(report["growth"]["changed"])
        self.assertEqual(len(grown.raw), len(image.raw))
        self.assertEqual(len(final.find("HELLO.TXT")["clusters"]), 1)
        self.independent_readback(grown, final, {**facts["files"], "HELLO.TXT": b"tiny"})

    def test_fat12_growth_distinguishes_empty_tail_tail_only_and_unaligned_cluster_moves(self):
        for physical, spc, extra_slots, moved in (
            (512, 1, 0, []),
            (512, 2, 0, ["volume-tail"]),
            (1024, 1, 16, ["existing-data-clusters"]),
        ):
            with self.subTest(physical=physical, spc=spc):
                image, fs, facts = self.prepare(bits=12, physical=physical, logical=512, cluster_sectors=spc)
                request = dict(
                    needs_growth=True,
                    required_usable_clusters=fs.cluster_count + 1,
                    root_entries=fs.root_count + extra_slots,
                )
                grown, final, growth = disk.grow_to_fit(image, fs, request, 512 * 1024 * 1024)
                self.assertGreater(grown.disk_size, image.disk_size)
                self.assertEqual(growth["physical_sector_bytes"], physical)
                self.assertEqual(growth["physical_addresses_changed"], bool(moved))
                self.assertEqual(growth["moved_regions"], moved)
                self.assertEqual(growth["cluster_data_moved"], bool(extra_slots))
                self.assertEqual(final.find("HELLO.TXT")["clusters"], [2, 4])
                for row in growth["relocations"]:
                    for side in ("source", "target"):
                        self.assertEqual(
                            divmod(row[side + "_offset"], physical), (row[side + "_lba"], row[side + "_in_sector"])
                        )
                    if row["region"] == "existing-data-clusters":
                        self.assertEqual(row["source_offset"], fs.cluster_offset(2))
                        self.assertEqual(row["target_offset"], final.cluster_offset(2))
                        if extra_slots:
                            self.assertEqual((row["source_in_sector"], row["target_in_sector"]), (512, 0))
                self.independent_readback(grown, final, facts["files"])

    def test_fat12_physical_logical_sector_sizes_and_all_ipl1_end_modes(self):
        for mode in ("cylinder-exclusive", "cylinder-inclusive", "chs-inclusive"):
            with self.subTest(mode=mode):
                raw, facts = fat_image(kind="hdi", bits=12, physical=512, logical=1024)
                raw = bytearray(raw)
                end = (
                    (0, 0, facts["cylinders"])
                    if mode == "cylinder-exclusive"
                    else (
                        (0, 0, facts["cylinders"] - 1)
                        if mode == "cylinder-inclusive"
                        else (facts["sectors"] - 1, facts["heads"] - 1, facts["cylinders"] - 1)
                    )
                )
                struct.pack_into("<BBH", raw, 4096 + 512 + 12, *end)
                image = parse_image(raw, "hdi")
                fs = disk.open_volume(image, partition_end_mode=mode)
                work = self.root / (mode + "-work")
                disk.extract(image, fs, work)
                content = b"S" * ((fs.info()["free_clusters"] + 80) * fs.cluster_bytes)
                (work / "files/HELLO.TXT").write_bytes(content)
                report, grown, final = self.pack(image, fs, work, self.root / mode)
                self.assertEqual(grown.sector_size, 512)
                self.assertEqual(final.bps, 1024)
                self.assertEqual(final.bits, 12)
                self.assertEqual(report["growth"]["partition_end_mode"], mode)
                self.assertEqual(disk.open_volume(grown, partition_end_mode=mode).info(), final.info())
                self.independent_readback(grown, final, {**facts["files"], "HELLO.TXT": content})

    def test_unpartitioned_hdi_grows_without_inventing_a_partition_table(self):
        image, fs, facts = self.prepare(bits=16, partitioned=False)
        work = self.root / "work"
        disk.extract(image, fs, work)
        content = b"U" * ((fs.info()["free_clusters"] + 30) * fs.cluster_bytes)
        (work / "files/HELLO.TXT").write_bytes(content)
        report, grown, final = self.pack(image, fs, work, self.root / "output")
        self.assertIsNone(report["growth"]["partition_end_mode"])
        self.assertEqual(report["volume"]["kind"], "unpartitioned")
        self.independent_readback(grown, final, {**facts["files"], "HELLO.TXT": content})

    def test_multisector_clusters_cross_16bit_sector_count_and_preserve_volume_tail(self):
        image, fs, facts = self.prepare(bits=16, cluster_sectors=4)
        self.assertNotEqual(struct.unpack_from("<H", image.disk, fs.offset + 19)[0], 0)
        work = self.root / "work"
        disk.extract(image, fs, work)
        content = b"B" * (16500 * fs.cluster_bytes)
        (work / "files/HELLO.TXT").write_bytes(content)
        report, grown, final = self.pack(image, fs, work, self.root / "output")
        self.assertEqual(final.spc, 4)
        self.assertEqual(struct.unpack_from("<H", grown.disk, fs.offset + 19)[0], 0)
        self.assertGreater(struct.unpack_from("<I", grown.disk, fs.offset + 32)[0], 0xFFFF)
        tail = next(item for item in report["growth"]["relocations"] if item["region"] == "volume-tail")
        self.assertGreater(tail["bytes"], 0)
        self.assertEqual(
            grown.disk[tail["target_offset"] : tail["target_offset"] + tail["bytes"]],
            image.disk[tail["source_offset"] : tail["source_offset"] + tail["bytes"]],
        )
        self.independent_readback(grown, final, {**facts["files"], "HELLO.TXT": content})
        from hdi_growth import allocation_requirements, grow_to_fit

        old_boot = bytearray(image.raw)
        old_boot[image.header_size + fs.offset + 1] = 28
        unsupported = parse_image(old_boot, "hdi")
        old_fs = disk.open_volume(unsupported, partition_end_mode="cylinder-exclusive")
        required = allocation_requirements(old_fs, [("HELLO.TXT", content)], [], [], [])
        with self.assertRaisesRegex(DiskError, "boot code overlaps"):
            grow_to_fit(unsupported, old_fs, required, 512 * 1024 * 1024)

    def test_root_and_subdirectory_capacity_is_included_in_the_growth_plan(self):
        image, fs, facts = self.prepare(bits=16)
        work = self.root / "work"
        disk.extract(image, fs, work)
        source = self.root / "one.bin"
        source.write_bytes(b"x")
        names = [f"F{i:03}.BIN" for i in range(75)] + [f"TREE/F{i:03}.BIN" for i in range(20)]
        changes = dump(
            self.root / "changes.json",
            {
                "format": "pc98-fat-changes-v1",
                "source_sha256": sha(image.raw),
                "mkdir": ["TREE"],
                "add": [{"path": name, "source": source.name} for name in names],
                "delete": [],
            },
        )
        report, grown, final = self.pack(
            image, fs, work, self.root / "output", changes=changes, allow_structure_changes=True
        )
        self.assertGreater(final.root_count, fs.root_count)
        self.assertEqual(len(final.find("TREE")["clusters"]), 2)
        self.assertTrue(report["growth"]["changed"])
        self.independent_readback(grown, final, {**facts["files"], **{name: b"x" for name in names}})

    def test_shrinkage_is_reused_before_growth_even_when_the_volume_starts_full(self):
        image, original, facts = self.prepare(bits=16)
        raw = bytearray(image.raw)
        # Independent fixture mutation: every unowned cluster is reserved as an orphan.
        for cluster in range(8, original.max_cluster + 1):
            for copy in range(original.copies):
                struct.pack_into(
                    "<H", raw, image.header_size + original.fat_start + copy * original.fat_bytes + cluster * 2, 0xFFFF
                )
        image = parse_image(raw, "hdi")
        fs = disk.open_volume(image, partition_end_mode="cylinder-exclusive")
        self.assertEqual(fs.info()["free_clusters"], 0)
        work = self.root / "work"
        disk.extract(image, fs, work)
        content = b"R" * (3 * fs.cluster_bytes)
        (work / "files/HELLO.TXT").write_bytes(content)
        (work / "files/SUB/日本.TXT").write_bytes(b"")
        report, grown, final = self.pack(image, fs, work, self.root / "output")
        self.assertFalse(report["growth"]["changed"])
        self.assertEqual(grown.disk_size, image.disk_size)
        self.independent_readback(grown, final, {**facts["files"], "HELLO.TXT": content, "SUB/日本.TXT": b""})

    def test_budget_and_fat_type_limits_fail_without_changing_source_or_outputs(self):
        image, fs, _ = self.prepare(bits=12)
        before = bytes(fs.data)
        work = self.root / "work"
        disk.extract(image, fs, work)
        content = b"L" * ((fs.info()["free_clusters"] + 30) * fs.cluster_bytes)
        (work / "files/HELLO.TXT").write_bytes(content)
        with self.assertRaisesRegex(DiskError, "max_image_bytes"):
            self.pack(image, fs, work, self.root / "budget", max_image_bytes=len(image.raw))
        (work / "files/HELLO.TXT").write_bytes(b"T" * (4100 * fs.cluster_bytes))
        with self.assertRaisesRegex(DiskError, "FAT12 usable cluster range"):
            self.pack(image, fs, work, self.root / "fat-type")
        self.assertEqual(bytes(fs.data), before)
        self.assertFalse((self.root / "budget").exists())
        self.assertFalse((self.root / "fat-type").exists())

    def test_nonterminal_and_explicit_partitions_do_not_move_unrelated_data(self):
        image, _, facts = self.prepare(bits=16)
        raw = bytearray(image.raw)
        table = image.header_size + image.sector_size
        raw[table + 32 : table + 64] = raw[table : table + 32]
        struct.pack_into("<H", raw, table + 32 + 10, 60)
        struct.pack_into("<H", raw, table + 14, 60)
        total = (60 * image.heads * image.sectors * image.sector_size - facts["start"]) // 512
        struct.pack_into("<H", raw, image.header_size + facts["start"] + 19, total)
        divided = parse_image(raw, "hdi")
        first = disk.open_volume(divided, partition_index=0, partition_end_mode="cylinder-exclusive")
        explicit = disk.open_volume(image, volume_offset=facts["start"], volume_size=image.disk_size - facts["start"])
        for label, base, fs in (("first", divided, first), ("explicit", image, explicit)):
            work = self.root / label
            disk.extract(base, fs, work)
            (work / "files/HELLO.TXT").write_bytes(b"N" * ((fs.info()["free_clusters"] + 10) * fs.cluster_bytes))
            with self.assertRaisesRegex(DiskError, "boundary|project growth adapter"):
                self.pack(base, fs, work, self.root / (label + "-out"))
            self.assertFalse((self.root / (label + "-out")).exists())
            self.assertEqual(bytes(fs.data), base.disk)

    def test_configured_pack_uses_growth_policy_and_cli_override(self):
        image, fs, facts = self.prepare(bits=16)
        path = self.root / "original.hdi"
        path.write_bytes(image.raw)
        config = dump(
            self.root / "config.json",
            {
                "format": options.CONFIG_FORMAT,
                "skill": "build-pc98-disk-toolchain",
                "options": {
                    "allocation_policy": "resize-chain",
                    "capacity_policy": "grow-hdi",
                    "partition_end_mode": "cylinder-exclusive",
                },
                "context": {},
            },
        )
        tool = ROOT / "skills/build-pc98-disk-toolchain/scripts/pc98_disk.py"
        work = self.root / "work"
        bound = ("--config", config)
        cli(tool, "extract", "--image", path, "--out-dir", work, *bound)
        content = b"C" * ((fs.info()["free_clusters"] + 20) * fs.cluster_bytes)
        (work / "files/HELLO.TXT").write_bytes(content)
        cli(
            tool,
            "pack",
            "--image",
            path,
            "--workspace",
            work,
            "--out-dir",
            self.root / "bad",
            "--capacity-policy",
            "fixed",
            *bound,
            expected=2,
        )
        output = self.root / "good"
        cli(tool, "pack", "--image", path, "--workspace", work, "--out-dir", output, *bound)
        cli(tool, "verify", "--image", output / "rebuilt.hdi", *bound)
        grown = parse_image((output / "rebuilt.hdi").read_bytes(), "hdi")
        final = disk.open_volume(grown, partition_end_mode="cylinder-exclusive")
        self.independent_readback(grown, final, {**facts["files"], "HELLO.TXT": content})
        self.assertEqual(path.read_bytes(), image.raw)
        self.assertFalse((self.root / "bad").exists())


if __name__ == "__main__":
    unittest.main()
