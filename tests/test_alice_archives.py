# SPDX-License-Identifier: GPL-2.0-only
import struct
import sys
import unittest
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.formats.archives import read_ald, read_dri
from pc98_toolkit.formats.zl import decode_zl, encode_zl


def ald():
    table = b"".join(n.to_bytes(3, "little") for n in (1, 2, 3, 4))
    mapping = bytes.fromhex("01 01 00 00 00 00 02 1a 00 01 01 00 01 02 00")
    first = struct.pack("<IIQ", 32, 3, 78) + b"title.sco\0".ljust(16, b"!") + b"abc"
    second = struct.pack("<IIQ", 32, 3, 44) + b"next.sco\0".ljust(16, b"!") + b"xyz"
    return (
        table.ljust(256, b"\0")
        + mapping.ljust(256, b"\0")
        + first.ljust(256, b"-")
        + second.ljust(256, b"_")
        + b"opaque footer"
    )


class Archives(unittest.TestCase):
    def test_checked_batch(self):
        from dataclasses import replace
        from unittest.mock import Mock

        arc = read_ald(ald())
        reopen = Mock(side_effect=read_ald)
        updated = arc.rebuild_checked([(1, b"x" * 257), (0, b"y")], reopen)
        reopen.assert_called_once_with(updated)
        self.assertEqual(read_ald(updated).payload(1), b"x" * 257)
        with self.assertRaisesRegex(ToolkitError, "duplicate"):
            arc.rebuild_checked([(0, b"1"), (0, b"2")], read_ald)
        with self.assertRaisesRegex(ToolkitError, "layout"):
            arc.rebuild_checked([], lambda data: replace(arc, entries=()))
        changed = replace(arc.entries[1], name="other")
        with self.assertRaisesRegex(ToolkitError, "metadata"):
            arc.rebuild_checked([], lambda data: replace(arc, entries=(arc.entries[0], changed)))
        with self.assertRaisesRegex(ToolkitError, "verification"):
            arc.rebuild_checked([(0, b"edited")], lambda data: arc)

    def test_dri(self):
        raw = struct.pack("<3H", 2, 3, 4).ljust(256, b"\0") + b"a" * 256 + b"b" * 256
        original = read_dri(raw)
        self.assertEqual(original.rebuild({}), raw)
        self.assertEqual(original.rebuild({1: b"b" * 256}), raw)
        moved = read_dri(original.rebuild({0: b"hello" * 60}))
        self.assertEqual(moved.payload(0), (b"hello" * 60).ljust(512, b"\0"))
        self.assertEqual(moved.payload(1), original.payload(1))
        self.assertEqual(moved.entries[1].offset, 768)
        for item in ({0: b""}, {True: b"x"}, {9: b"?"}, {1: "not bytes"}, {0: bytes(65535 * 256)}):
            with self.assertRaises(ToolkitError):
                original.rebuild(cast(Any, item))
        for malformed in (b"", raw[:-1], raw + b"x", b"\2\0\1" + raw[3:], b"\2\0\2" + raw[3:]):
            with self.assertRaises(ToolkitError):
                read_dri(malformed)

    def test_dri_zl_resource(self):
        bmp = struct.pack("<2sI4xIIiiHHI20x", b"BM", 1082, 1078, 40, 2, -1, 1, 8, 0) + bytes(1028)
        data = encode_zl(bmp)
        raw = struct.pack("<3H", 2, 3, 4).ljust(512, b"\0") + data.ljust(256, b"\0")
        archive = read_dri(raw)
        self.assertEqual(archive.resource(0), bytes(256))
        self.assertEqual(decode_zl(archive.resource(1)), bmp)
        self.assertEqual(archive.rebuild({1: archive.resource(1)}), raw)
        with self.assertRaises(ToolkitError):
            decode_zl(archive.payload(1))
        for bad in (raw[:-1] + b"!", raw[:516] + b"\xff" + raw[517:], raw[:4] + b"\x05" + raw[5:] + bytes(256)):
            with self.assertRaises(ToolkitError):
                read_dri(bad).resource(1)
        padded = archive.payload(1)
        self.assertEqual(read_ald(read_ald(ald()).rebuild({0: padded})).resource(0), padded)

    def test_empty_link_table_opt_in(self):
        raw = struct.pack("<3H", 2, 2, 3).ljust(256, b"\0") + b"x" * 256
        dri = read_dri(raw, allow_empty_table=True)
        self.assertEqual(dri.payload(0), b"")
        self.assertEqual(dri.payload(1), b"x" * 256)
        self.assertEqual(dri.rebuild({}), raw)
        with self.assertRaises(ToolkitError):
            dri.rebuild({0: b"x"})
        with self.assertRaises(ToolkitError):
            read_dri(raw[:4] + b"\2\0\3" + raw[7:], allow_empty_table=True)
        volume = b"\2" + ald()[1:]
        with self.assertRaises(ToolkitError):
            read_ald(volume)
        archive = read_ald(volume, allow_empty_table=True)
        self.assertEqual(archive.entries[0].logical_ids, ())
        self.assertEqual(archive.rebuild({}), volume)
        self.assertEqual(archive.payload(1), b"xyz")

    def test_full_directory(self):
        raw = struct.pack("<128H", *range(2, 130)) + bytes(127 * 256)
        self.assertEqual(read_dri(raw).rebuild({}), raw)

    def test_ald(self):
        raw = ald()
        archive = read_ald(raw)
        self.assertEqual(archive.rebuild({0: b"abc"}), raw)
        self.assertEqual(archive.entries[0].name, "title.sco")
        self.assertEqual(archive.entries[0].logical_ids, (1, 4))
        self.assertEqual(archive.entries[1].timestamp, 44)
        edited = read_ald(archive.rebuild({0: b"A" * 400}))
        self.assertEqual(edited.payload(0), b"A" * 400)
        self.assertEqual(edited.payload(1), b"xyz")
        self.assertEqual(edited.entries[1].offset, 1056)
        self.assertEqual(edited.raw[1024:], raw[768:])
        self.assertEqual(edited.raw[256:516], raw[256:516])
        self.assertEqual(edited.raw[520:544], raw[520:544])
        self.assertEqual(read_ald(archive.rebuild({1: b""})).payload(1), b"")
        for disk in (False, 0, 2):
            with self.assertRaises(ToolkitError):
                read_ald(raw, disk=disk)
        for off, replacement in ((6, b"\0"), (512, b"\x10"), (516, b"\xff"), (528, b"n" * 16)):
            with self.assertRaises(ToolkitError):
                read_ald(raw[:off] + replacement + raw[off + len(replacement) :])
