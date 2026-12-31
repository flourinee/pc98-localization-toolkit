# SPDX-License-Identifier: GPL-2.0-only
import random
import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.formats.qnt import decode_qnt, encode_qnt, inflate
from pc98_toolkit.formats.raster import Raster
from pc98_toolkit.formats.zl import decode_zl, encode_zl


def example(colors=bytes(range(12)), mask=bytes(range(4)), version=1, size=48, depth=24):
    a, b = zlib.compress(colors), zlib.compress(mask)
    return struct.pack("<4s10I4x", b"QNT\0", version, size, 1, 3, 2, 2, depth, 1, len(a), len(b)) + a + b


def bmp(bits):
    start = 54 + (4 << bits)
    return struct.pack("<2sI4xIIiiHHI20x", b"BM", start + 4, start, 40, 2, -1, 1, bits, 0) + bytes(start - 54 + 4)


class Images(unittest.TestCase):
    def test_qnt_predictor(self):
        frame = decode_qnt(example())
        self.assertEqual(frame.pixels, bytes([8, 4, 0, 254, 254, 254, 255, 255, 255, 243, 247, 251]))
        self.assertEqual(frame.alpha, bytes([0, 255, 254, 251]))
        self.assertEqual(encode_qnt(frame, template=example()), example())
        rng = random.Random(20)
        for w, h in ((1, 1), (4, 3), (3, 2), (5, 5)):
            for alpha in (b"", rng.randbytes(w * h)):
                image = Raster(w, h, 24, rng.randbytes(w * h * 3), 2, 3, alpha=alpha)
                self.assertEqual(decode_qnt(encode_qnt(image, template=example())), image)

    def test_alpha_only(self):
        frame = Raster(3, 3, 24, b"", alpha=bytes(range(9)))
        raw = encode_qnt(frame)
        self.assertEqual(struct.unpack_from("<I", raw, 32)[0], 0)
        self.assertEqual(len(zlib.decompress(raw[48:])), 16)
        self.assertEqual(decode_qnt(raw), frame)
        self.assertEqual(encode_qnt(frame, template=raw), raw)
        for layout in (bytes(9), bytes(12), bytes(16)):
            mask = zlib.compress(layout)
            blob = raw[:36] + struct.pack("<I8x", len(mask)) + mask
            self.assertEqual(decode_qnt(blob).alpha, bytes(9))
        with self.assertRaises(ToolkitError):
            decode_qnt(raw[:36] + bytes(12))

    def test_qnt_boundaries(self):
        for raw in (
            b"",
            bytes(48),
            example(version=3),
            example(size=40),
            example(depth=8),
            example()[:-1],
            example(colors=b""),
            example(mask=b""),
            example(mask=bytes(5)),
        ):
            with self.assertRaises(ToolkitError):
                decode_qnt(raw)
        good = zlib.compress(b"rgb")
        for malformed in (good[:-1], good + good, b"junk"):
            with self.assertRaises(ToolkitError):
                inflate(malformed, 3)
        with self.assertRaises(ToolkitError):
            encode_qnt(Raster(1, 1, 16, b"ab"))

    def test_zl(self):
        source = b""
        encoded = b""
        for bits in (4, 8):
            source = bmp(bits)
            encoded = encode_zl(source)
            self.assertEqual(decode_zl(encoded), source)
            self.assertEqual(encode_zl(source, template=encoded), encoded)
        for raw in (
            b"",
            bytes(17),
            b"ZL4" + encoded[3:],
            encoded[:8] + bytes(4) + encoded[12:],
            encoded[:12] + b"\x01" + encoded[13:],
        ):
            with self.assertRaises(ToolkitError):
                decode_zl(raw)
        for data in (
            b"",
            bytes(54),
            source[:-1],
            source[:28] + b"\x01" + source[29:],
            source[:46] + (257).to_bytes(4, "little") + source[50:],
            source[:10] + (54).to_bytes(4, "little") + source[14:],
        ):
            with self.assertRaises(ToolkitError):
                encode_zl(data)
