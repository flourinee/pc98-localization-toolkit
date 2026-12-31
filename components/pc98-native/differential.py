# SPDX-License-Identifier: GPL-2.0-only
"""Run only against a staged deployment in a fresh interpreter."""

import os
import random
import sys
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any, cast
from unittest.mock import patch

SKILLS = Path(sys.argv.pop(1)).resolve()
sys.path[:0] = [str(SKILLS / "pc98-runtime"), str(SKILLS / "build-pc98-fonts/assets")]
sys.path.extend(str(folder) for folder in SKILLS.glob("*/scripts"))
os.environ["PC98_BACKEND"] = "native"
import lzss_toolkit as z
from pc98_toolkit import native


class Differential(unittest.TestCase):
    def setUp(self):
        usage = patch.object(native, "_used", set[str]())
        usage.start()
        self.addCleanup(usage.stop)

    def test_reflection_contract(self):
        module = cast(ModuleType, native._extension())
        if hasattr(module, "ENGINE_FIELDS"):
            from runpy import run_path

            vectors = Path(__file__).resolve().parents[2] / "tests/reflection_vectors.py"
            run_path(str(vectors))["check"](module)
            self.assertTrue(callable(native.resolve("engine_boundaries", SKILLS)))
            self.assertTrue(callable(native.resolve("compare_garbro", SKILLS)))
        else:
            self.assertFalse(hasattr(module, "engine_boundaries"))
            self.assertFalse(hasattr(module, "compare_garbro"))

    def test_raster_kernels(self):
        from pc98_toolkit.errors import ToolkitError
        from pc98_toolkit.formats import pms, qnt, vsp
        from pc98_toolkit.formats.raster import Raster

        rng = random.Random(98)
        for w, h in ((1, 1), (3, 2), (16, 5), (8, 480), (264, 7)):
            n = w * h
            for raw in (bytes(n), rng.randbytes(n), b"\xff" * n, (bytes(range(8)) * (n // 8 + 1))[:n]):
                samples = [
                    (pms, Raster(w, h, 8, raw, palette=bytes(768))),
                    (pms, Raster(w, h, 16, raw * 2, alpha=raw)),
                    (qnt, Raster(w, h, 24, raw * 3, alpha=raw)),
                    (qnt, Raster(w, h, 24, b"", alpha=raw)),
                ]
                if w % 8 == 0:
                    samples.append((vsp, Raster(w, h, 4, bytes(v & 15 for v in raw), palette=bytes(48), bank=4)))
                for codec, frame in samples:
                    name = codec.__name__.rsplit(".", 1)[1]
                    encode, decode = getattr(codec, "encode_" + name), getattr(codec, "decode_" + name)
                    with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
                        packed = encode(frame)
                        self.assertEqual(decode(packed), frame)
                    self.assertEqual(encode(frame), packed)
                    self.assertEqual(decode(packed), frame)
        # Include streams the canonical encoders never emit, with matching error precedence.
        for stride in (1, 2):
            for _ in range(300):
                stream = rng.randbytes(28)
                result: Any = None
                with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
                    try:
                        result = pms._decode(stream, 4, 2, stride)
                    except ToolkitError as error:
                        message = str(error)
                    else:
                        message = ""
                if message:
                    with self.assertRaises(ToolkitError) as bad:
                        pms._decode(stream, 4, 2, stride)
                    self.assertEqual(str(bad.exception), message)
                else:
                    self.assertEqual(pms._decode(stream, 4, 2, stride), result)
        self.assertTrue(
            {f"{name}_{op}" for name in ("pms", "qnt", "vsp") for op in ("encode", "decode")}
            <= native.used_capabilities()
        )

    def test_disc(self):
        from pc98_toolkit.disc import edc, mode1_payloads
        from pc98_toolkit.errors import AdapterError

        rng = random.Random(98)
        group = bytearray()
        expected = bytearray()
        for i in range(4349, 4607):
            frame = i + 150
            stamp = bytes(int(str(v), 16) for v in (frame // 4500, frame // 75 % 60, frame % 75))
            payload = rng.randbytes(2048)
            head = b"\0" + b"\xff" * 10 + b"\0" + stamp + b"\1" + payload
            group += head + edc(head).to_bytes(4, "little") + bytes(284)
            expected += payload
        self.assertEqual(mode1_payloads(bytes(group), 4349), expected)
        for pos, message in [(0, "Mode 1"), (255 * 2352 + 2067, "EDC"), (256 * 2352 + 12, "Mode 1")]:
            bad = group.copy()
            bad[pos] ^= 1
            with self.assertRaisesRegex(AdapterError, message):
                mode1_payloads(bytes(bad), 4349)
        self.assertIn("mode1_payloads", native.used_capabilities())

    def test_difference_runs(self):
        from pc98_toolkit.binary import difference_runs

        rng = random.Random(1995)
        for a, b in [
            (b"", b""),
            (b"", b"x"),
            (b"abc", b"abcx"),
            (b"xz", b"yzq"),
            (b"x", b"yz"),
            (b"x" * 4400, b"y" * 4400),
            (b"x" * 4400, b"y" * 4096 + b"x" * 304),
            (bytes(12289), bytes(8191) + b"!!" + bytes(4095) + b"xx"),
            (rng.randbytes(17000), rng.randbytes(18000)),
        ]:
            for left, right in ((a, b), (b, a)):
                with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
                    expected = difference_runs(left, right, 77)
                self.assertEqual(difference_runs(left, right, 77), expected)
        self.assertIn("difference_runs", native.used_capabilities())

    def test_fields(self):
        module = cast(ModuleType, native._extension())
        self.assertIsNotNone(module)
        with self.assertRaises(ValueError):
            module.relocate_fields(b"", ((0, 1),))
        with self.assertRaises(ValueError):
            module.lzss_compress(b"", ())
        for bad in (
            (True, 1, 0, False, True),
            (0, True, 1, True, False),
            (0, 1, True, False, False),
            (0, 1, 1, 1, False),
            (0, 1, 1, True, 1),
            (2**80, 1, 1, True, True),
            (0, 1, -(2**80), True, False),
            (0, 3, 0, False, False),
            (3, 2, 0, False, False),
        ):
            fields_bad = (cast(Any, bad),)
            with self.assertRaises(ValueError):
                module.relocate_fields(bytes(4), fields_bad)
            with (
                patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")),
                self.assertRaises(ValueError) as py,
            ):
                native.relocate_fields(bytes(4), fields_bad)
            with self.assertRaises(type(py.exception)) as cpp:
                native.relocate_fields(bytes(4), fields_bad)
            self.assertEqual(str(cpp.exception), str(py.exception))
        rng = random.Random(991)
        for n in (0, 1, 87, 1024):
            data = rng.randbytes(5 * n)
            fields = []
            for i in range(n):
                width = rng.choice((1, 2, 4))
                signed = bool(i % 2)
                limit = 1 << (width * 8 - signed)
                value = rng.randrange(-limit if signed else 0, limit)
                fields.append((i * 5, width, value, signed, bool(i % 3)))
            with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
                expected = native.relocate_fields(data, fields)
            self.assertEqual(native.relocate_fields(data, fields), expected)
        self.assertIn("relocate_fields", native.used_capabilities())

    def test_auto_policy(self):
        with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="auto")):
            for name in native.ENABLED:
                self.assertIsNotNone(native.resolve(name, SKILLS))
            self.assertIsNone(native.resolve("lzss_decompress", SKILLS))
            self.assertIsNone(native.resolve("verify_bitmap", SKILLS))
            self.assertIsNone(native.resolve("difference_runs", SKILLS))
            self.assertIsNone(native.resolve("relocate_fields", SKILLS))
            self.assertEqual(z.decompress(z.compress(b"123" * 100, z.Params()), 300, z.Params()), b"123" * 100)

    def test_images(self):
        from compare_vram import decode
        from indexed_compare import Frame, compare_frames

        rng = random.Random(98)
        raw = bytearray(rng.randbytes(4 * 0x8000))
        with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
            reference = decode(raw)
        self.assertEqual(decode(raw), reference)
        raw[32000] ^= 1
        self.assertEqual(decode(raw), reference)
        with self.assertRaises(ValueError):
            decode(raw[:-1])
        palette = ((0, 0, 0), (10, 20, 30), (10, 20, 30))
        for i in range(75):
            data = bytes(rng.randrange(3) for _ in range(11 * 13))
            a = Frame(11, 13, data, palette, i % 3 if i % 2 else None)
            b = Frame(11, 13, data[::-1] if i % 3 else data, palette[::-1] if i % 4 else palette, None if i % 5 else 2)
            with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
                expected = compare_frames(a, b)
            self.assertEqual(compare_frames(a, b), expected)
        self.assertTrue({"decode_planar", "compare_indexed"} <= native.used_capabilities())

    def test_pcm(self):
        import tempfile
        import wave

        from audit_audio import scan_wav

        rng = random.Random(98)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pcm.wav"
            for width in (1, 2, 3, 4):
                for channels in (1, 2):
                    limit = 1 << (8 * width - 1)
                    samples = [-limit] * 12 + [limit - 1, 0, -1, 1]
                    raw = b"".join(
                        (i + (128 if width == 1 else 0)).to_bytes(width, "little", signed=width > 1) for i in samples
                    ) + rng.randbytes(width * 64)
                    with wave.open(str(path), "wb") as stream:
                        stream.setparams((channels, width, 44100, 0, "NONE", ""))
                        stream.writeframesraw(raw)
                    with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
                        expected = scan_wav(path)
                    for chunk in (1, 7, 65536, 1048576):
                        self.assertEqual(scan_wav(path, chunk), expected)
                    path.write_bytes(path.read_bytes()[:-1])
                    with self.assertRaises(ValueError):
                        scan_wav(path)
        self.assertIn("pcm_stats", native.used_capabilities())

    def test_bitmap(self):
        from common.pc98_font import Bmp1Image, FontLayout, FontMap, slot_for_jis, verify_bmp

        rng = random.Random(98)
        for width in (15, 16, 17, 33):
            stride = ((width + 31) // 32) * 4
            layout = FontLayout("test", width, 11, 9, 9, 9, 9, 0, 0, 0, 0, 33, 33, 33, 33, "cp932")
            entries = tuple(slot_for_jis(layout, 33, 33).to_entry(str(i), "fixture") for i in range(3))
            for entry, x in zip(entries, (1, 3, 1), strict=True):
                entry["glyph_x"], entry["glyph_y"] = x, 1
            mapping = FontMap(layout, entries, {}, {})
            for black in (0, 1):
                for height in (-11, 11):
                    buf = bytearray(rng.randbytes(11 * stride + 62))
                    original = Bmp1Image(buf, 62, width, height, stride, black)
                    rendered = Bmp1Image(bytearray(buf), 62, width, -height, stride, black)
                    rendered.clear(1, 1, 9, 9)
                    for template in (None, original, Bmp1Image(buf, 62, width, height, stride, 1 - black)):
                        with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
                            expected = verify_bmp(mapping, rendered, template)
                        self.assertEqual(verify_bmp(mapping, rendered, template), expected)
        self.assertIn("verify_bitmap", native.used_capabilities())

    def test_lzss(self):
        rng = random.Random(98)
        for low in (1, 2):
            for data in (b"A", b"ABAB", b"X" * 37):
                self.cross(data, z.Params(len_add=low, f=low))
        for i in range(360):
            n = 1 << rng.randrange(13)
            low = rng.randrange(1, 7)
            p = z.Params(
                n=n,
                f=low + rng.randrange(16),
                len_add=low,
                r0=rng.randrange(n),
                bias=rng.randint(-20000, 20000),
                pos_mode=("abs", "sub", "add")[i % 3],
                flags_msb=bool(i & 1),
                len_high=bool(i & 2),
                fill=rng.randrange(256),
            )
            block = rng.randbytes(rng.randrange(32))
            data = block * rng.randrange(50) + rng.randbytes(rng.randrange(100))
            self.cross(data, p)
        for block in (b"A" * 100000, rng.randbytes(4096) * 3, b"ABCABCXABCY", b""):
            self.cross(block, z.Params())
        for raw in (b"", b"\x00", b"\x00\x05", b"\x01A"):
            with self.assertRaisesRegex(ValueError, "expected 10 output bytes"):
                z.decompress(raw, 10, z.Params())
        self.assertEqual(z.decompress(bytes.fromhex("0141eef0"), 2, z.PRESETS["okumura"]()), b"AA")
        self.assertTrue({"lzss_compress", "lzss_decompress"} <= native.used_capabilities())

    def cross(self, data, p):
        with self.subTest(size=len(data), params=p):
            a = z._compress_python(data, p)
            b = z.compress(data, p)
            self.assertEqual(a, b)
            for packed in (a, b):
                self.assertEqual(z._decompress_python(packed, len(data), p), data)
                self.assertEqual(z.decompress(packed, len(data), p), data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
