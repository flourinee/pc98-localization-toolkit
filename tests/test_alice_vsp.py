# SPDX-License-Identifier: GPL-2.0-only
import random
import struct
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.formats.raster import Raster
from pc98_toolkit.formats.vsp import decode_vsp, encode_vsp


class VSP(unittest.TestCase):
    def test_hand_encoded_plane_and_previous_column(self):
        header = struct.pack("<4HBB", 2, 4, 4, 6, 0, 7) + bytes((1, 2, 3)) + bytes(45)
        blob = header + bytes([2, 0, 0x80, 0x01, 6, 3, 1, 4, 1, 5, 1] + [0, 1] * 4)
        image = decode_vsp(blob)
        first = b"\x01" + b"\x0e" * 7
        self.assertEqual(image.pixels, first * 2 + first[::-1] * 2)
        self.assertEqual((image.x, image.y, image.bank), (16, 4, 7))
        self.assertEqual(image.palette[:3], bytes([34, 51, 17]))
        self.assertEqual(encode_vsp(image, template=blob), blob)
        edited = replace(image, pixels=bytes(32))
        self.assertEqual(decode_vsp(encode_vsp(edited, template=blob)), edited)

    def test_literals_long_runs_and_inversion_reset(self):
        data = struct.pack("<4HBB", 0, 0, 1, 2, 0, 1) + bytes(48)
        frame = decode_vsp(data + bytes((1, 1, 255, 6, 7, 0, 3, 0, 3, 1, 4, 1)))
        self.assertEqual(frame.pixels, bytes([5] * 8 + [15] * 8))
        rng = random.Random(7)
        for pixels in (bytes(16 * 480), bytes([7]) * (16 * 480), bytes(rng.randrange(16) for _ in range(320))):
            image = Raster(16, len(pixels) // 16, 4, pixels, palette=bytes(48))
            self.assertEqual(decode_vsp(encode_vsp(image)), image)

    def test_zero_prior_and_legacy_pms(self):
        blank = struct.pack("<4HBB", 0, 0, 1, 1, 0, 0) + bytes(48 + 8)
        self.assertEqual(decode_vsp(blank).pixels, bytes(8))
        header = struct.pack("<6H20x", 1, 1, 4, 2, 1, 0xABCD)
        raw = header + bytes(768) + bytes([253, 0, 1, 255, 1])
        image = decode_vsp(raw)
        self.assertEqual((image.width, image.height, image.x, image.y), (4, 2, 1, 1))
        self.assertEqual(image.pixels, b"\1" * 8)
        self.assertEqual(encode_vsp(image, template=raw), raw)
        changed = replace(image, pixels=b"abcdefgh")
        result = encode_vsp(changed, template=raw)
        self.assertEqual(result[:32], header)
        self.assertEqual(decode_vsp(result), changed)
        for bad in (raw[:12] + b"!" + raw[13:], raw[:9] + b"!" + raw[10:], raw[:-1]):
            with self.assertRaises(ToolkitError):
                decode_vsp(bad)
        with self.assertRaises(ToolkitError):
            encode_vsp(image, template=blank)

    def test_copy_and_alternating_compression(self):
        image = Raster(16, 100, 4, (b"\x0f" * 16 + bytes(16)) * 50, palette=bytes(48))
        raw = encode_vsp(image)
        self.assertEqual(raw[58:], bytes([2, 49, 255, 0] + [3, 99] * 3 + [0, 99] * 4))
        self.assertEqual(decode_vsp(raw), image)

    def test_invalid(self):
        header = struct.pack("<4HBB", 0, 0, 1, 1, 0, 0) + bytes(48)
        for data in (
            b"",
            header[:8] + b"\1" + header[9:],
            bytes(58),
            header[:10] + bytes([16]) + bytes(47),
            header + bytes([0, 0]),
            header + bytes([3, 0]),
            header + bytes([1, 1]),
            header + bytes([7]),
        ):
            with self.assertRaises(ToolkitError):
                decode_vsp(data)
        good = Raster(8, 1, 4, bytes(8), palette=bytes(48))
        for fields in (
            dict(width=0),
            dict(depth=7),
            dict(pixels=b""),
            dict(palette=b""),
            dict(alpha=b"a"),
            dict(pixels=bytes([24] * 8)),
            dict(palette=b"a" * 48),
            dict(x=-1),
            dict(y=-1),
            dict(bank=256),
            dict(depth=8, palette=bytes(768), bank=1),
            dict(depth=16, pixels=bytes(16), palette=b"", alpha=b"a"),
        ):
            with self.assertRaises(ToolkitError):
                replace(good, **fields)
        for change in (
            dict(x=1),
            dict(width=4, pixels=bytes(4)),
            dict(x=640),
            dict(y=480),
            dict(depth=8, palette=bytes(768)),
        ):
            with self.assertRaises(ToolkitError):
                encode_vsp(replace(good, **change))
