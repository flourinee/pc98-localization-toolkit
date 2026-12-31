# SPDX-License-Identifier: GPL-2.0-only
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/build-pc98-disk-toolchain/scripts"))
import pc98_disk as disk
from disk_formats import DiskError, parse_image, select_volume, sha

from disk_fixtures import corrupt_link, fat_image


class DiskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-disks-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def open(self, **kwargs):
        raw, facts = fat_image(**kwargs)
        image = parse_image(raw, facts["kind"])
        return image, disk.open_volume(image), facts

    def test_info_reads_each_usable_fat_entry_once_and_excludes_padding(self):
        for bits, bad in ((12, 0xFF7), (16, 0xFFF7)):
            with self.subTest(bits=bits):
                image, _, facts = self.open(kind="hdi", bits=bits)
                count = (image.disk_size - facts["data_start"]) // facts["cluster_bytes"]
                last = count + 1
                # Mark the last usable cluster bad and poison the next entry in both FAT copies.
                raw = corrupt_link(image.raw, facts, last, bad)
                raw = corrupt_link(raw, facts, last + 1, bad)
                fs = disk.open_volume(parse_image(raw, "hdi"))
                before = bytes(fs.data)
                with (
                    patch.object(fs, "get_fat", wraps=fs.get_fat) as lookup,
                    patch.object(struct, "iter_unpack", wraps=struct.iter_unpack) as unpack,
                ):
                    info = fs.info()
                if bits == 12:
                    self.assertEqual([call.args[0] for call in lookup.call_args_list], list(range(2, last + 1)))
                else:
                    lookup.assert_not_called()
                    unpack.assert_called_once()
                    fmt, table = unpack.call_args.args
                    self.assertEqual(fmt, "<H")
                    self.assertEqual(len(table), 2 * count)
                # The independent fixture owns 2..6, leaves 7 orphaned, and has two reserved entries.
                self.assertEqual(info["unreferenced_or_bad_allocations"], 2)
                self.assertEqual(info["free_clusters"], count - 7)
                self.assertEqual(info["free_bytes"], (count - 7) * facts["cluster_bytes"])
                self.assertEqual(fs.data, before)
                fs.set_fat(last, 0)
                updated = fs.info()
                self.assertEqual(updated["unreferenced_or_bad_allocations"], 1)
                self.assertEqual(updated["free_clusters"], count - 6)

    def test_zero_length_release_and_tail_zeroing(self):
        _, fs, _ = self.open()
        with self.assertRaisesRegex(DiskError, "resize-chain"):
            fs.replace("HELLO.TXT", b"")
        fs.replace("HELLO.TXT", b"a")
        chain = fs.find("HELLO.TXT")["clusters"]
        for i, cluster in enumerate(chain):
            at = fs.cluster_offset(cluster)
            self.assertEqual(fs.data[at + int(i == 0) : at + fs.cluster_bytes], bytes(fs.cluster_bytes - int(i == 0)))
        fs.replace("HELLO.TXT", b"", "resize-chain")
        self.assertEqual(fs.find("HELLO.TXT")["start_cluster"], 0)
        self.assertTrue(all(fs.get_fat(c) == 0 for c in chain))
        fs.scan()
        self.assertFalse(fs.find("HELLO.TXT")["clusters"])

    def changes(self, image, **values):
        path = self.root / "changes.json"
        disk.save_json(path, {"format": "pc98-fat-changes-v1", "source_sha256": sha(image.raw), **values})
        return path

    def test_fdi_fat12_and_hdi_fat16_extract_actual_files_and_no_edit_identity(self):
        for kind, bits, logical in (("fdi", 12, 256), ("fdi", 12, 1024), ("fdi", 12, 512), ("hdi", 16, 512)):
            with self.subTest(kind=kind, bits=bits, logical=logical):
                image, fs, facts = self.open(kind=kind, bits=bits, logical=logical)
                self.assertEqual(fs.bits, bits)
                folder = self.root / f"{kind}-{bits}-{logical}"
                disk.extract(image, fs, folder)
                for name, content in facts["files"].items():
                    self.assertEqual((folder / "files" / name).read_bytes(), content)
                result = disk.pack(image, fs, folder, folder / "rebuilt", no_edit=True)
                self.assertTrue(result["no_edit_identity"])
                self.assertEqual((folder / "rebuilt" / ("rebuilt." + kind)).read_bytes(), image.raw)

    def test_container_split_join_preserves_nonzero_header_and_opaque_trailer(self):
        image, _, _ = self.open(declared_includes_header=True)
        disk.split(image, self.root / "parts")
        report = disk.join(image, self.root / "parts", self.root / "joined", no_edit=True)
        self.assertEqual(report["source_sha256"], report["output_sha256"])
        (self.root / "parts/header.bin").write_bytes(bytes(image.header_size))
        with self.assertRaises(DiskError):
            disk.join(image, self.root / "parts", self.root / "bad")
        self.assertFalse((self.root / "bad").exists())

    def test_physical_and_logical_sector_sizes_are_not_conflated(self):
        image, fs, facts = self.open(kind="hdi", physical=512, logical=1024)
        self.assertEqual(fs.offset, facts["heads"] * facts["sectors"] * 512)
        self.assertEqual(fs.bps, 1024)
        self.assertEqual(fs.contents(fs.find("HELLO.TXT")), facts["files"]["HELLO.TXT"])

    def test_ambiguous_ipl1_end_requires_explicit_convention(self):
        raw, facts = fat_image(kind="hdi", bits=16)
        changed = bytearray(raw)
        struct.pack_into("<H", changed, 4096 + facts["physical"] + 14, facts["cylinders"] - 1)
        image = parse_image(changed, "hdi")
        with self.assertRaisesRegex(DiskError, "ambiguous"):
            disk.open_volume(image)
        fs = disk.open_volume(image, partition_end_mode="cylinder-inclusive")
        self.assertEqual(fs.contents(fs.find("HELLO.TXT")), facts["files"]["HELLO.TXT"])

    def test_multiple_partitions_and_explicit_volume_bounds(self):
        raw, facts = fat_image(kind="hdi", bits=16)
        changed = bytearray(raw)
        table = 4096 + facts["physical"]
        changed[table + 5 * 32 : table + 6 * 32] = changed[table : table + 32]
        struct.pack_into("<H", changed, table + 5 * 32 + 10, facts["cylinders"] - 1)
        image = parse_image(changed, "hdi")
        with self.assertRaisesRegex(DiskError, "slot explicitly"):
            disk.open_volume(image)
        with self.assertRaises(DiskError):
            disk.open_volume(image, partition_index=0)
        with self.assertRaises(DiskError):
            disk.open_volume(image, volume_offset=facts["start"], volume_size=image.disk_size - facts["start"])
        original = parse_image(raw, "hdi")
        fs = disk.open_volume(original, volume_offset=facts["start"], volume_size=original.disk_size - facts["start"])
        self.assertEqual(fs.bits, 16)
        with self.assertRaises(DiskError):
            select_volume(original, volume_offset=original.disk_size - 1, volume_size=512)

    def test_fixed_chain_growth_rejected_then_resize_chain_uses_only_free_clusters(self):
        image, fs, facts = self.open()
        disk.extract(image, fs, self.root / "work")
        content = b"G" * (facts["logical"] * 3 + 17)
        (self.root / "work/files/HELLO.TXT").write_bytes(content)
        with self.assertRaisesRegex(DiskError, "extra clusters"):
            disk.pack(image, fs, self.root / "work", self.root / "denied")
        self.assertFalse((self.root / "denied").exists())
        result = disk.pack(
            image, disk.open_volume(image), self.root / "work", self.root / "grown", allocation_policy="resize-chain"
        )
        rebuilt = parse_image((self.root / "grown/rebuilt.fdi").read_bytes(), "fdi")
        verified = disk.open_volume(rebuilt)
        self.assertEqual(verified.find("HELLO.TXT")["clusters"], [2, 4, 8, 9])
        self.assertEqual(verified.contents(verified.find("HELLO.TXT")), content)
        for path in ("SUB/日本.TXT", "LONGNA~1.TXT"):
            self.assertEqual(verified.contents(verified.find(path)), facts["files"][path])
        orphan = facts["data_start"] + 5 * facts["logical"]
        self.assertEqual(
            rebuilt.disk[orphan : orphan + facts["logical"]], image.disk[orphan : orphan + facts["logical"]]
        )
        self.assertEqual(rebuilt.disk[: facts["fat_start"]], image.disk[: facts["fat_start"]])
        self.assertTrue(result["unrelated_bytes_preserved"])

    def test_shrink_preserves_metadata_and_releases_clusters_only_when_requested(self):
        for policy, expected in (("preserve-chain", [2, 4]), ("resize-chain", [2])):
            image, fs, facts = self.open()
            original_entry = bytes.fromhex(fs.find("HELLO.TXT")["raw_hex"])
            fs.replace("HELLO.TXT", b"tiny", policy)
            entry = fs.find("HELLO.TXT")
            self.assertEqual(entry["clusters"], expected)
            self.assertEqual(bytes.fromhex(entry["raw_hex"])[:26], original_entry[:26])
            self.assertEqual(fs.contents(entry), b"tiny")

    def test_structural_changes_mkdir_add_delete_and_lfn_metadata(self):
        image, fs, facts = self.open()
        disk.extract(image, fs, self.root / "work")
        (self.root / "new.txt").write_bytes(b"NEW-FILE")
        plan = self.changes(
            image,
            mkdir=["GAME", "GAME/UI"],
            add=[{"path": "GAME/UI/NEW.TXT", "source": "new.txt"}],
            delete=["LONGNA~1.TXT"],
        )
        with self.assertRaisesRegex(DiskError, "allow_structure_changes"):
            disk.pack(image, fs, self.root / "work", self.root / "denied", changes=plan)
        disk.pack(image, fs, self.root / "work", self.root / "packed", changes=plan, allow_structure_changes=True)
        verified = disk.open_volume(parse_image((self.root / "packed/rebuilt.fdi").read_bytes(), "fdi"))
        self.assertEqual(verified.contents(verified.find("GAME/UI/NEW.TXT")), b"NEW-FILE")
        with self.assertRaises(DiskError):
            verified.find("LONGNA~1.TXT")
        self.assertNotEqual(verified.data[facts["root_start"] + 3 * 32 + 11], 0x0F)

    def test_missing_extra_and_tampered_workspace_files_fail_before_output(self):
        image, fs, _ = self.open()
        disk.extract(image, fs, self.root / "work")
        path = self.root / "work/files/EMPTY.DAT"
        path.unlink()
        with self.assertRaisesRegex(DiskError, "missing exported"):
            disk.pack(image, fs, self.root / "work", self.root / "bad")
        path.write_bytes(b"")
        extra = self.root / "work/files/EXTRA.BIN"
        extra.write_bytes(b"unlisted")
        with self.assertRaisesRegex(DiskError, "unlisted"):
            disk.pack(image, fs, self.root / "work", self.root / "bad")
        extra.unlink()
        manifest = json.loads((self.root / "work/manifest.json").read_text(encoding="utf-8"))
        manifest["entries"][0]["exported_path"] = "../escape"
        disk.save_json(self.root / "work/manifest.json", manifest)
        with self.assertRaisesRegex(DiskError, "identity"):
            disk.pack(image, fs, self.root / "work", self.root / "bad")
        self.assertFalse((self.root / "bad").exists())

    def test_fat16_rejects_a_divergent_copy(self):
        raw, facts = fat_image(kind="hdi", bits=16)
        damaged = corrupt_link(raw, facts, 2, 0xFFF7, copies=(1,))
        with self.assertRaises(DiskError):
            disk.open_volume(parse_image(damaged, "hdi"))

    def test_bad_fat_copies_cycles_crosslinks_and_truncation_rejected(self):
        raw, facts = fat_image()
        for damaged in (
            corrupt_link(raw, facts, 2, 2),
            corrupt_link(raw, facts, 2, 0),
            corrupt_link(raw, facts, 2, 0xFF7),
            corrupt_link(raw, facts, 2, 0xFFF, copies=(1,)),
        ):
            with self.assertRaises(DiskError):
                disk.open_volume(parse_image(damaged, "fdi"))
        changed = bytearray(raw)
        struct.pack_into("<H", changed, 4096 + facts["data_start"] + facts["logical"] + 64 + 26, 2)
        with self.assertRaisesRegex(DiskError, "cross-linked"):
            disk.open_volume(parse_image(changed, "fdi"))
        with self.assertRaisesRegex(DiskError, "truncated"):
            parse_image(raw[:-100], "fdi")

    def test_stable_id_exports_handle_windows_reserved_names(self):
        raw, facts = fat_image()
        changed = bytearray(raw)
        changed[4096 + facts["root_start"] : 4096 + facts["root_start"] + 11] = b"CON     TXT"
        image = parse_image(changed, "fdi")
        fs = disk.open_volume(image)
        with self.assertRaisesRegex(DiskError, "export_layout=ids"):
            disk.extract(image, fs, self.root / "tree")
        disk.extract(image, fs, self.root / "ids", "ids")
        report = disk.pack(image, fs, self.root / "ids", self.root / "rebuilt", no_edit=True)
        self.assertTrue(report["no_edit_identity"])

    def test_change_plan_traversal_and_wrong_source_are_rejected(self):
        image, fs, _ = self.open()
        disk.extract(image, fs, self.root / "work")
        plan = self.changes(image, add=[{"path": "NEW.TXT", "source": "../outside"}])
        with self.assertRaises(DiskError):
            disk.pack(image, fs, self.root / "work", self.root / "bad", changes=plan, allow_structure_changes=True)
        data = json.loads(plan.read_text(encoding="utf-8"))
        data["source_sha256"] = "0" * 64
        disk.save_json(plan, data)
        with self.assertRaisesRegex(DiskError, "source hash"):
            disk.pack(image, fs, self.root / "work", self.root / "bad", changes=plan, allow_structure_changes=True)

    def test_cluster_exhaustion_root_full_and_subdirectory_growth(self):
        image, fs, facts = self.open()
        original = bytes(fs.data)
        with self.assertRaisesRegex(DiskError, "insufficient"):
            fs.replace("HELLO.TXT", b"X" * (fs.info()["free_bytes"] + 3 * fs.cluster_bytes), "resize-chain")
        self.assertEqual(bytes(fs.data), original)
        for index in range(59):
            fs.add(f"F{index:04}.DAT", b"")
        with self.assertRaisesRegex(DiskError, "root directory is full"):
            fs.add("FULL.DAT", b"")
        fs = disk.open_volume(image)
        for index in range(20):
            fs.add(f"SUB/F{index:04}.DAT", b"")
        self.assertEqual(fs.find("SUB")["clusters"], [3, 8])
        self.assertEqual(fs.contents(fs.find("HELLO.TXT")), facts["files"]["HELLO.TXT"])

    def test_fat12_links_cross_a_sector_and_dbcs_trail_backslash_is_a_name_byte(self):
        image, fs, facts = self.open()
        content = b"Z" * (350 * fs.cluster_bytes + 7)
        fs.replace("HELLO.TXT", content, "resize-chain")
        self.assertEqual(fs.contents(fs.find("HELLO.TXT")), content)
        self.assertEqual(fs.get_fat(341), 342)
        fs.add("表.TXT", b"DBCS")
        self.assertEqual(bytes.fromhex(fs.find("表.TXT")["raw_hex"])[:2], "表".encode("cp932"))
        self.assertIn(0x5C, "表".encode("cp932"))
        rebuilt = parse_image(image.header + bytes(fs.data) + image.trailer, "fdi")
        disk.extract(rebuilt, disk.open_volume(rebuilt), self.root / "dbcs")
        self.assertEqual((self.root / "dbcs/files/表.TXT").read_bytes(), b"DBCS")

    def test_invalid_lfn_bpb_and_reused_outputs_rejected(self):
        raw, facts = fat_image()
        corrupt = bytearray(raw)
        corrupt[4096 + facts["root_start"] + 3 * 32 + 13] ^= 1
        with self.assertRaisesRegex(DiskError, "LFN"):
            disk.open_volume(parse_image(corrupt, "fdi"))
        corrupt = bytearray(raw)
        struct.pack_into("<H", corrupt, 4096 + 17, 0)
        with self.assertRaisesRegex(DiskError, "FAT12/16"):
            disk.open_volume(parse_image(corrupt, "fdi"))
        image = parse_image(raw, "fdi")
        disk.extract(image, disk.open_volume(image), self.root / "work")
        disk.extract(image, disk.open_volume(image), self.root / "work")
        with self.assertRaisesRegex(DiskError, "outside exported"):
            disk.pack(image, disk.open_volume(image), self.root / "work", self.root / "work/files/rebuilt")

    def test_pack_cannot_replace_workspace_parent_or_publish_ambiguous_cp932_name(self):
        image, fs, _ = self.open()
        output = self.root / "export"
        workspace = output / "editable"
        disk.extract(image, fs, workspace)
        with self.assertRaises(DiskError):
            disk.pack(image, fs, workspace, output)
        self.assertTrue((workspace / "manifest.json").is_file())
        with self.assertRaisesRegex(DiskError, "round-trip"):
            fs.add("〜.TXT", b"data")
        self.assertFalse((output / "rebuilt.fdi").exists())

    def test_disk_cli_configuration_and_installed_standalone_skill(self):
        import install

        from helpers import cli, dump, options

        image, fs, _ = self.open()
        image_path = self.root / "original.fdi"
        image_path.write_bytes(image.raw)
        target = self.root / "installed"
        result = install.install(ROOT, target, ["build-pc98-disk-toolchain"])
        self.assertEqual(result["skills"], ["build-pc98-disk-toolchain"])
        config = dump(
            self.root / "config.json",
            {
                "format": options.CONFIG_FORMAT,
                "skill": "build-pc98-disk-toolchain",
                "options": {"no_edit": True, "allow_runtime_checks": False},
                "context": {},
            },
        )
        tool = target / "build-pc98-disk-toolchain/scripts/pc98_disk.py"
        cli(tool, "extract", "--image", image_path, "--out-dir", self.root / "cli-work", "--config", config)
        cli(
            tool,
            "pack",
            "--image",
            image_path,
            "--workspace",
            self.root / "cli-work",
            "--out-dir",
            self.root / "cli-out",
            "--config",
            config,
        )
        self.assertEqual((self.root / "cli-out/rebuilt.fdi").read_bytes(), image.raw)
        self.assertEqual(image_path.read_bytes(), image.raw)
        install.uninstall(target)

    def test_volume_label_is_not_decoded_as_a_short_filename(self):
        raw, facts = fat_image()
        data = bytearray(raw)
        label = bytearray(32)
        label[:11] = b"1234567" + "表".encode("cp932") + b"  "
        label[11] = 8
        at = 4096 + facts["root_start"] + 5 * 32
        data[at : at + 32] = label
        image = parse_image(data, "fdi")
        fs = disk.open_volume(image)
        self.assertEqual(fs.info()["files"], 4)
        disk.extract(image, fs, self.root / "work")
        report = disk.pack(image, fs, self.root / "work", self.root / "out", no_edit=True)
        self.assertTrue(report["no_edit_identity"])


if __name__ == "__main__":
    unittest.main()
