# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.formats.pms import decode_pms, encode_pms
from pc98_toolkit.formats.raster import Raster
from pc98_toolkit.errors import ToolkitError


def stream(blob, w, h, depth=16, flags=0, start=48, aux=0):
    return struct.pack("<2sHHBB8x6I8x", b"PM", 1, 48, depth, flags, 10, 20, w, h, start, aux) + blob


class PMS(unittest.TestCase):
    def test_indexed_and_native_rgb565(self):
        raw = stream(bytes([252, 0, 248, 249, 255, 3, 254, 3]) + bytes(768), 6, 3, 8, aux=56)
        decoded = decode_pms(raw)
        self.assertEqual(decoded.pixels, bytes([248, 249]) * 9)
        self.assertEqual(encode_pms(decoded, template=raw), raw)
        self.assertEqual(decode_pms(encode_pms(decoded)), decoded)
        # Two repeated pairs, diagonal copies and shared high bits of RGB565.
        data = stream(bytes([252, 0, 1, 0, 2, 0, 250, 251, 249, 1, 255, 255, 0]), 4, 2)
        self.assertEqual(decode_pms(data).pixels, bytes.fromhex("010002000100020002000100ffff1ce6"))

    def test_literals_alpha_and_long_runs(self):
        pixels = bytes([0xff, 0x7f]) * 300 + bytes([1, 0, 248, 222]) * 150
        image = Raster(300, 2, 16, pixels, 10, 20, alpha=b"\xff" * 600)
        self.assertEqual(decode_pms(encode_pms(image, template=stream(b"ab", 1, 1))), image)
        mono = Raster(4, 1, 16, bytes((255, 0, 1, 0)) * 2)
        self.assertEqual(decode_pms(encode_pms(mono)), mono)

    def test_corrupt_records(self):
        for raw in (b"", bytes(48), stream(b"a", 1, 1, 24), stream(b"", 1, 1),
                    stream(b"a", 1, 1, 8, flags=8), stream(b"a", 1, 1, 8),
                    stream(b"a", 1, 1, 8, aux=50), stream(bytes(800), 1, 1, 8, aux=48),
                    stream(b"a", 1, 1, flags=8), stream(b"abcd", 1, 1, flags=8, aux=55),
                    stream(bytes((255, 0)), 1, 1), stream(bytes((1, 0, 255, 0)), 1, 2),
                    stream(bytes([251]), 1, 1), stream(bytes([253, 0, 0, 0]), 1, 1),
                    stream(bytes([249, 5, 0]), 6, 1)):
            with self.assertRaises(ToolkitError):
                decode_pms(raw)
        with self.assertRaises(ToolkitError):
            encode_pms(Raster(1, 1, 24, b"abc"))
