# SPDX-License-Identifier: GPL-2.0-only
import importlib
import os
import sys
import sysconfig
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any, cast
from unittest.mock import patch

SKILLS = Path(__file__).resolve().parents[1] / "skills"
sys.path.insert(0, str(SKILLS / "pc98-runtime"))
from pc98_toolkit import binary, native
from pc98_toolkit.errors import ToolkitError


class BinaryBatch(unittest.TestCase):
    def test_encoded_boundaries(self):
        fields = [
            (0, 1, -128, True, True),
            (1, 2, -32768, True, False),
            (3, 4, 4294967295, False, True),
            (8, 4, -2, True, True),
        ]
        data = bytes(range(12))
        expected = bytes.fromhex("800080ffffffff07fffffffe")
        with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")):
            self.assertEqual(native.relocate_fields(data, fields), expected)
            self.assertEqual(native.relocate_fields(data, []), data)
        with patch.object(native, "resolve", return_value=native._relocate_python):
            self.assertEqual(native.relocate_fields(data, fields), expected)
        self.assertEqual(data, bytes(range(12)))
        self.assertEqual(binary.u16le(expected, 1), 32768)
        self.assertEqual(binary.u32le(expected, 3), 4294967295)
        self.assertEqual(binary.safe_relative_posix("aa\\scene"), "aa/scene")
        self.assertEqual(binary.check_int(1, "v", 1, 1), 1)
        for path in ("", "..", "/dir", "C:/dir", "a\0b"):
            with self.assertRaises(ToolkitError):
                binary.safe_relative_posix(path)
        for value in (False, -1, 2):
            with self.assertRaises(ToolkitError):
                binary.check_int(value, "v", 0, 1)

    def test_strict_and_legacy_api_two(self):
        module = ModuleType("strict")
        module.__dict__["STRICT_FIELDS"] = True
        good = [(0, 1, 66, False, False)]
        with patch.object(native, "_extension", return_value=module), patch.object(native, "resolve") as load:
            load.return_value.return_value = b"B"
            with patch.object(native, "_validate_fields", side_effect=AssertionError):
                self.assertEqual(native.relocate_fields(b"A", good), b"B")
            load.return_value.side_effect = ValueError("native failure")
            with self.assertRaisesRegex(ToolkitError, "invalid relocation field types"):
                native.relocate_fields(b"A", [(True, 1, 1, True, True)])
            with self.assertRaisesRegex(ValueError, "native failure"):
                native.relocate_fields(b"A", good)
            del module.__dict__["STRICT_FIELDS"]
            load.return_value.reset_mock()
            with self.assertRaisesRegex(ToolkitError, "invalid relocation field types"):
                native.relocate_fields(b"A", [(True, 1, 1, True, True)])
            load.return_value.assert_not_called()

    def test_invalid_fields(self):
        for bad in (
            (True, 1, 0, False, True),
            (0, True, 0, True, True),
            (0, 1, True, True, False),
            (0, 1, 0, 0, True),
            (0, 1, 0, True, 0),
            (-1, 1, 0, False, False),
            (0, 3, 0, False, True),
            (1, 2, 0, False, True),
            (0, 1, 128, True, False),
            (0, 1, -1, False, False),
            (0, 2, -32769, True, False),
        ):
            with self.assertRaises(ToolkitError):
                native.relocate_fields(bytes(2), [cast(Any, bad)])
        with self.assertRaises(ToolkitError):
            native.relocate_fields(bytes(3), [(0, 2, 0, True, False), (1, 1, 5, False, True)])

    def test_ranges(self):
        a = b"\1" * 8192
        b = b"\1" * 4095 + b"\2" + b"\1" * 4096
        self.assertEqual(binary.difference_runs(a, b), [binary.make_run(a, b, 4095, 4096, 0)])
        self.assertEqual(binary.difference_runs(b"ab", b"ccaa"), [binary.make_run(b"ab", b"ccaa", 0, 4, 0)])
        self.assertEqual(binary.difference_runs(b"ab", b"a"), [binary.make_run(b"ab", b"a", 1, 2, 0)])
        self.assertEqual(binary.difference_runs(b"ab", b"xb"), [binary.make_run(b"ab", b"xb", 0, 1, 0)])
        with patch.object(native, "resolve") as kernel:
            kernel.return_value.return_value = [[0, 1]]
            self.assertEqual(binary.difference_runs(b"x", b"y", 4), [binary.make_run(b"x", b"y", 0, 1, 4)])


class Loader(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(patch.object(native, "PACKAGE", self.root))
        self.enterContext(patch.object(native, "_used", set()))
        native._extension.cache_clear()
        self.addCleanup(native._extension.cache_clear)
        (self.root / native.MANIFEST).touch()
        self.lib = ModuleType("_pc98_native")
        self.lib.__file__ = str(self.root / native.FILENAME)
        self.lib.__dict__.update(
            API_VERSION=native.API,
            lzss_compress=lambda *args: bytes.fromhex("0141000f"),
            lzss_decompress=lambda *args: b"A" * 19,
            decode_planar=lambda *args: bytes(256000),
            compare_indexed=lambda *args: [(1, [0, 0, 0, 0]), (0, None)],
            pcm_stats=lambda *args: (4, 4, 4, 1 << 31, 1, 0),
            relocate_fields=native._relocate_python,
            difference_runs=lambda *args: [[0, 2], [3, 4]],
            verify_bitmap=lambda *args: ([0], 0, 0),
        )
        self.info: dict[str, Any] = dict(
            format="pc98-native-v1",
            api=native.API,
            filename=native.FILENAME,
            platform=sysconfig.get_platform(),
            sha256="ok",
            capabilities=native.capabilities(self.lib),
        )
        self.enterContext(patch.object(importlib, "import_module", return_value=self.lib))
        self.enterContext(patch.object(native, "read_json", return_value=self.info))
        self.enterContext(patch.object(native, "sha256_file", return_value="ok"))

    def test_optional_kernels_and_missing_capabilities(self):
        with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="auto")):
            self.assertIsNone(native.resolve("qnt_decode", self.root.parents[1]))
            self.assertIsNone(native.resolve("pms_decode", self.root.parents[1], automatic=False))
        for name in ("qnt_decode", "mode1_payloads"):
            with patch.object(self.lib, name, create=True, return_value=b"wrong"):
                self.info["capabilities"] = native.capabilities(self.lib)
                with self.assertRaisesRegex(ToolkitError, "self-test"):
                    native.selftest()

    def test_select_and_test(self):
        native.selftest()
        with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="native")):
            self.assertTrue(callable(native.resolve("pcm_stats", self.root.parents[1])))
            self.assertEqual(native.used_capabilities(), {"pcm_stats"})
        for name in self.info["capabilities"]:
            with patch.object(self.lib, name, return_value=None), self.assertRaisesRegex(ToolkitError, "self-test"):
                native.selftest()
        with (
            patch.object(native, "_extension", return_value=None),
            self.assertRaisesRegex(ToolkitError, "incompatible"),
        ):
            native.selftest()
        self.info["capabilities"] = []
        with self.assertRaisesRegex(ToolkitError, "incompatible"):
            native.selftest()
        self.info["sha256"] = "changed"
        with self.assertRaisesRegex(ToolkitError, "hash mismatch"):
            native.selftest()
        self.info["api"] = -1
        with self.assertRaisesRegex(ToolkitError, "incompatible"):
            native.selftest()

    def test_rejected_extension(self):
        with patch.object(Path, "is_symlink", return_value=True), self.assertRaisesRegex(ToolkitError, "link"):
            native._extension()
        self.lib.__file__ = None
        with self.assertRaisesRegex(ToolkitError, "differs"):
            native._extension()
        self.info["api"] = -1
        self.assertIsNone(native._extension())
        native._extension.cache_clear()
        self.info["format"] = "wrong"
        with self.assertRaisesRegex(ToolkitError, "invalid"):
            native._extension()
