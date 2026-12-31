# SPDX-License-Identifier: GPL-2.0-only
"""Reject unsupported FAT, volume and workspace inputs without mutating the source."""

import struct
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from disk_fixtures import corrupt_link, fat_image
from helpers import cli, dump, skill

disk = skill("build-pc98-disk-toolchain", "pc98_disk")
import disk_formats as formats
import fat_volume as fat
import hdi_growth as growth
from disk_formats import DiskError, parse_image, select_volume


class DiskBoundaries(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.file = self.tmp / "fixture.fdi"
        self.raw, self.facts = fat_image()
        self.file.write_bytes(self.raw)
        self.image = parse_image(self.raw, "fdi")
        self.fs = disk.open_volume(self.image)
        self.region = self.fs.region
        self.workspace = self.tmp / "work"
        self.output = self.tmp / "out"

    def test_geometry_ipl1_boundary_and_explicit_selection(self):
        for index, value in [(8, 0), (24, 0), (12, 5)]:
            buf = bytearray(self.raw)
            struct.pack_into("<I", buf, index, value)
            with self.assertRaises(DiskError):
                parse_image(buf, "fdi")
        with self.assertRaises(DiskError):
            parse_image(self.raw, "d88")
        self.assertEqual(formats.read_image(self.file, "fdi"), self.image)
        for path in [self.file, self.tmp]:
            with self.assertRaises(DiskError):
                formats.read_image(path, max_image_bytes=32)
        raw, facts = fat_image(kind="hdi")
        image = parse_image(raw, "hdi")
        at = image.header_size + image.sector_size
        for off, content in [(8, b"\xff"), (8, bytes(4)), (12, b"\xff" * 4), (32, raw[at : at + 32])]:
            b = bytearray(raw)
            b[at + off : at + off + len(content)] = content
            with self.subTest(offset=off, content=content), self.assertRaises(DiskError):
                formats.partitions(parse_image(bytes(b), "hdi"))
        with self.assertRaisesRegex(DiskError, "truncated"):
            formats.partitions(replace(image, raw=raw[: at + 20]))
        for segment in [b"", bytes(64)]:
            with self.assertRaises(DiskError):
                formats.fat_volume_bytes(segment, 0)
        bad: list[dict[str, Any]] = [
            dict(partition_index=6),
            dict(partition_end_mode="bad"),
            dict(partition_end_mode="cylinder-inclusive"),
            dict(volume_size=10),
        ]
        for args in bad:
            with self.assertRaises(DiskError):
                select_volume(image, **args)
        with self.assertRaises(DiskError):
            select_volume(self.image, partition_index=0)
        result = select_volume(self.image, volume_offset=0, volume_size=self.image.disk_size)
        self.assertEqual(result["kind"], "explicit")
        self.assertEqual(select_volume(image)["offset"], facts["start"])

    def test_file_name_rules_escape_e5_and_invalid_components(self):
        for raw in [b" " * 11, b"\xffMISSINGTXT"]:
            with self.assertRaises(DiskError):
                fat.short_name(raw, "ascii")
        ch = b"\xe5\x40".decode("cp932")
        encoded = fat.encode_short_name(ch + ".TXT", "cp932")
        self.assertEqual(encoded[0], 5)
        self.assertEqual(fat.short_name(encoded, "cp932"), ch + ".TXT")
        for name in ["/root", "A/../B", "abc..txt", "a b.txt", "日", "123456789.bin"]:
            with self.subTest(name=name), self.assertRaises(DiskError):
                fat.encode_short_name(name, "ascii")

    def test_fat_boot_directory_and_chain_invariants(self):
        data = bytearray(self.image.disk)
        with self.assertRaises(DiskError):
            fat.FatVolume(data, dict(self.region, offset=-1))
        root = self.fs.root_start
        sub = self.fs.cluster_offset(3)
        cases = [
            (0, b"\0", "boot"),
            (13, b"\x03", "cluster geometry"),
            (19, b"\xff\xff", "exceeds confirmed"),
            (19, b"\x01\0", "metadata"),
            (22, b"\x01\0", "too short"),
            (21, b"\xf8", "media marker"),
            (root + 4 * 32, b"\0", "orphan LFN"),
            (root + 4 * 32, b"\xe5", "orphan LFN"),
            (root + 11, b"\xc0", "attribute"),
            (sub + 26, b"\x06", "dot-directory"),
            (sub, b"\0", "lacks dot"),
            (root + 32, data[root : root + 11], "duplicate"),
            (root + 28, b"\xff\xff", "size"),
            (root + 32 + 26, b"\x02", "cross-linked"),
        ]
        for index, raw, why in cases:
            changed = data.copy()
            changed[index : index + len(raw)] = raw
            with self.subTest(problem=why), self.assertRaisesRegex(DiskError, why):
                fat.FatVolume(changed, self.region)
        changed = corrupt_link(self.raw, self.facts, 1, 0)
        with self.assertRaisesRegex(DiskError, "reserved entry"):
            disk.open_volume(parse_image(changed, "fdi"))
        actions: list[tuple[Any, list[Any]]] = [
            (self.fs.write, [-1, b"!"]),
            (self.fs.set_fat, [1, 0]),
            (self.fs.cluster_offset, [1]),
            (self.fs.check_lfn, [[0] * 21, b" " * 11]),
            (self.fs.replace, ["SUB", b""]),
            (self.fs.replace, ["HELLO.TXT", b"x", "bad"]),
            (self.fs.delete, ["SUB"]),
            (self.fs.free_slot, [("missing",)]),
            (self.fs.add, ["EMPTY.DAT", b""]),
            (self.fs.add, ["NEW.DAT", None]),
        ]
        for action, args in actions:
            with self.subTest(fn=action), self.assertRaises(DiskError):
                action(*args)
        with self.assertRaisesRegex(DiskError, "32-bit field"):

            class Oversize:
                def __len__(self):
                    return 2**32

            self.fs.replace("HELLO.TXT", Oversize())
        self.fs.replace("HELLO.TXT", self.facts["files"]["HELLO.TXT"])
        for name, content in [("HELLO.TXT", b"a"), ("EMPTY.DAT", b"b"), ("HELLO.TXT", b"c")]:
            self.fs.replace(name, content, "resize-chain")
            self.fs.scan()
            self.assertEqual(self.fs.contents(self.fs.find(name)), content)
        self.fs.data[root + 5 * 32 : root + 63 * 32] = b"\xe5" * 32 * 58
        self.fs.data[root + 63 * 32 : root + 64 * 32] = self.fs.data[root + 3 * 32 : root + 4 * 32]
        with self.assertRaisesRegex(DiskError, "unterminated LFN"):
            self.fs.scan()

    def test_fat32_length_rejected_after_geometry_check(self):
        buf = bytearray(256 * 65590)
        buf[0] = 0xEB
        struct.pack_into("<HBHBHHBH", buf, 11, 256, 1, 1, 1, 16, 0, 0xF0, 1)
        struct.pack_into("<I", buf, 32, 65590)
        with self.assertRaisesRegex(DiskError, "FAT32-sized"):
            fat.FatVolume(buf, dict(offset=0, bytes=len(buf)))

    def test_hdi_allocation_planning_and_growth_bounds(self):
        def plan(**kw):
            return growth.allocation_requirements(
                self.fs, **dict(dict(mkdir=[], delete=[], replacements=[], additions=[]), **kw)
            )

        self.assertEqual(plan(replacements=[("HELLO.TXT", b"a")], delete=["LONGNA~1.TXT"])["net_cluster_change"], -2)
        invalid: list[dict[str, Any]] = [dict(delete=["SUB"]), dict(mkdir=["sub"]), dict(additions=[("X/Y", b"")])]
        for opts in invalid:
            with self.assertRaises(DiskError):
                plan(**opts)
        self.assertFalse(plan(mkdir=["NEW"], additions=[("NEW/FILE", b"hi")])["needs_growth"])
        with patch.object(self.fs, "root_count", 65536), self.assertRaisesRegex(DiskError, "root directory"):
            plan()
        with self.assertRaises(DiskError):
            growth.terminal_mode(self.image, self.fs)
        raw, _ = fat_image(kind="hdi")
        image = parse_image(raw, "hdi")
        fs = disk.open_volume(image)
        self.assertEqual(growth.terminal_mode(image, fs), "cylinder-exclusive")
        for mode in ["multiple", "ambiguous", "short"]:
            entry = {"index": fs.region["index"], "offset": fs.offset, "end_candidates": {"first": image.disk_size - 5}}
            with patch.object(growth, "partitions", return_value=[entry]), self.assertRaises(DiskError):
                if mode == "multiple":
                    entry["offset"] = fs.offset + 1024
                if mode == "ambiguous":
                    entry["end_candidates"]["second"] = image.disk_size
                growth.terminal_mode(image, fs)
        req = dict(needs_growth=True, required_usable_clusters=fs.max_cluster, root_entries=fs.root_count)
        with (
            patch.object(fs, "cluster_count", fs.reserved_value),
            self.assertRaisesRegex(DiskError, "reserved cluster"),
        ):
            growth.grow_to_fit(image, fs, req, 2**40)
        with self.assertRaisesRegex(DiskError, "CHS"):
            growth.grow_to_fit(replace(self.image, format="hdi", heads=300), self.fs, req, 2**40)
        # This geometry exceeds the container field but not CHS. No oversized allocation is allowed.
        huge = replace(self.image, format="hdi", cylinders=200, heads=256, sectors=256)
        with (
            patch.object(growth, "bytearray", create=True, side_effect=AssertionError("unexpected allocation")),
            self.assertRaisesRegex(DiskError, "container size"),
        ):
            growth.grow_to_fit(huge, self.fs, req, 2**40)
        with patch.object(fs, "fat_bytes", 65536 * fs.bps), self.assertRaisesRegex(DiskError, "BPB fields"):
            growth.grow_to_fit(image, fs, req, 2**40)

    def test_workspace_and_container_identity_checks(self):
        image, work, out = self.image, self.workspace, self.output
        with self.assertRaises(DiskError):
            disk.safe_relative(work, "bad\\file")
        with patch.object(Path, "resolve", side_effect=[work, self.tmp]), self.assertRaisesRegex(DiskError, "leaves"):
            disk.safe_relative(work, "inside")
        with self.assertRaises(DiskError):
            disk.host_path({}, "unknown")
        with (
            patch.object(disk, "host_path", return_value="files/alias"),
            self.assertRaisesRegex(DiskError, "collision"),
        ):
            disk.workspace_manifest(image, self.fs, "tree")
        with self.assertRaises(DiskError):
            disk.emit_image(out, image, b"bad", {})
        for mode in ["inspect", "list"]:
            cli(disk.__file__, mode, "--image", self.file)
        cli(disk.__file__, "split", "--image", self.file, "--out-dir", self.tmp, expected=2)
        cli(disk.__file__, "split", "--image", self.file, "--out-dir", work)
        join = [disk.__file__, "join", "--image", self.file, "--workspace", work, "--out-dir"]
        cli(*join, work, expected=2)
        cli(*join, out, "--no-edit")
        self.assertEqual((out / "rebuilt.fdi").read_bytes(), self.raw)
        with self.assertRaises(DiskError):
            disk.join(image, work, self.tmp)
        (work / "disk.bin").write_bytes(bytes(image.disk_size))
        with self.assertRaisesRegex(DiskError, "no-edit"):
            disk.join(image, work, out, True)
        dump(work / "manifest.json", {})
        with self.assertRaisesRegex(DiskError, "identity"):
            disk.join(image, work, out)

    def test_changes_and_guarded_pack(self):
        plan = self.tmp / "plans/changes.json"
        base = dict(format="pc98-fat-changes-v1", source_sha256=formats.sha(self.raw))
        for bad in [{}, dict(base, add="bad"), dict(base, add=[{}]), dict(base, mkdir=["A"], delete=["a"])]:
            with self.assertRaises(DiskError):
                disk.read_changes(dump(plan, bad), self.image)

        def pack(**kw):
            return disk.pack(self.image, self.fs, self.workspace, self.output, **kw)

        for option in ["bad", "grow-hdi"]:
            with self.assertRaises(DiskError):
                pack(capacity_policy=option)
        with self.assertRaisesRegex(DiskError, "max_image_bytes"):
            disk.pack(
                replace(self.image, format="hdi"),
                self.fs,
                self.workspace,
                self.output,
                capacity_policy="grow-hdi",
                allocation_policy="resize-chain",
                max_image_bytes=5,
            )
        disk.extract(self.image, self.fs, self.workspace)
        with self.assertRaisesRegex(DiskError, "separate"):
            disk.pack(self.image, self.fs, self.workspace, plan.parent, changes=dump(plan, base))
        dump(plan, dict(base, add=[dict(path="HELLO.TXT", source="item")]))
        with self.assertRaisesRegex(DiskError, "regular"):
            pack(changes=plan, allow_structure_changes=True)
        (plan.parent / "item").touch()
        with self.assertRaisesRegex(DiskError, "existing"):
            pack(changes=plan, allow_structure_changes=True)
        dump(plan, dict(base, delete=["HELLO.TXT"]))
        with self.assertRaisesRegex(DiskError, "no-edit"):
            pack(changes=plan, allow_structure_changes=True, no_edit=True)
        self.fs.data[-1] ^= 1
        with self.assertRaisesRegex(DiskError, "byte-identical"):
            pack(no_edit=True)
        dump(self.workspace / "manifest.json", [])
        with self.assertRaisesRegex(DiskError, "manifest"):
            pack()
