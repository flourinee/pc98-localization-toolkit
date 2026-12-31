# SPDX-License-Identifier: GPL-2.0-only
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.formats.pms import decode_pms, encode_pms
from pc98_toolkit.formats.raster import Raster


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
        pixels = bytes([0xFF, 0x7F]) * 300 + bytes([1, 0, 248, 222]) * 150
        image = Raster(300, 2, 16, pixels, 10, 20, alpha=b"\xff" * 600)
        self.assertEqual(decode_pms(encode_pms(image, template=stream(b"ab", 1, 1))), image)
        mono = Raster(4, 1, 16, bytes((255, 0, 1, 0)) * 2)
        self.assertEqual(decode_pms(encode_pms(mono)), mono)

    def test_compressed_rows(self):
        image = Raster(16, 4, 8, b"ab" * 8 + b"cd" * 8 + b"ab" * 16, palette=bytes(768))
        raw = encode_pms(image)
        self.assertEqual(raw[816:], bytes.fromhex("fc056162fc056364fe0dff0d"))
        self.assertEqual(decode_pms(raw), image)
        for depth in (8, 16):
            mixed = Raster(256, 2, depth, bytes(range(256)) * (depth // 4), palette=bytes(768) if depth == 8 else b"")
            self.assertEqual(decode_pms(encode_pms(mixed)), mixed)
            image = Raster(259, 2, depth, b"\xff" * (518 * (depth // 8)), palette=bytes(768) if depth == 8 else b"")
            self.assertEqual(decode_pms(encode_pms(image)), image)

    def test_template_fields(self):
        image = Raster(4, 1, 16, b"ab" * 4)
        for version, size in ((1, 48), (2, 64)):
            template = bytearray(stream(b"", 1, 1, start=size) + bytes(range(size - 48)) + b"xy")
            template[2] = version
            template[4] = size
            template[8:12] = bytes.fromhex("01023412")
            template[40] = size + 2
            raw = bytes(template) + b"note"
            original = decode_pms(raw)
            self.assertEqual(encode_pms(original, template=raw), raw)
            edited = encode_pms(image, template=raw)
            self.assertEqual(edited[:6], raw[:6])
            self.assertEqual(edited[8:16], raw[8:16])
            self.assertEqual(edited[44:size], raw[44:size])
            self.assertEqual(edited[struct.unpack_from("<I", edited, 40)[0] :], b"note")
            self.assertEqual(decode_pms(edited), image)

    def test_corrupt_records(self):
        for raw in (
            b"",
            bytes(48),
            stream(b"a", 1, 1, 24),
            stream(b"", 1, 1),
            b"PM\2" + stream(b"xy", 1, 1)[3:],
            stream(b"", 1, 1)[:40] + b"\xff" + bytes(10),
            stream(bytes.fromhex("010002000300fa"), 2, 2),
            stream(bytes.fromhex("0100020003000400fb0500"), 2, 3),
            stream(b"a", 1, 1, 8, flags=8),
            stream(b"a", 1, 1, 8),
            stream(b"a", 1, 1, 8, aux=50),
            stream(bytes(800), 1, 1, 8, aux=48),
            stream(b"a", 1, 1, flags=8),
            stream(b"abcd", 1, 1, flags=8, aux=55),
            stream(bytes((255, 0)), 1, 1),
            stream(bytes((1, 0, 255, 0)), 1, 2),
            stream(bytes([251]), 1, 1),
            stream(bytes([253, 0, 0, 0]), 1, 1),
            stream(bytes([249, 5, 0]), 6, 1),
        ):
            with self.assertRaises(ToolkitError):
                decode_pms(raw)
        with self.assertRaises(ToolkitError):
            encode_pms(Raster(1, 1, 24, b"abc"))
