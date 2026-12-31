# SPDX-License-Identifier: GPL-2.0-only
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from test_relocation import digest

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.patches import BLOCK, apply, difference, install, pack, source_path


class PatchTests(unittest.TestCase):
    def test_patch(self):
        patch: dict[str, object] = {}
        for a, b in [(b"", b"abc"), (b"abc", b""), (b"x" * BLOCK, b"x" * BLOCK + b"abc"), (b"abc", b"x" * 24)]:
            patch = difference(a, b)
            self.assertEqual(apply(a, patch), b)
            with self.assertRaises(AdapterError):
                apply(a + b"?", patch)
        for changes in (dict(size=0), dict(blocks=["AAAA"]), dict(blocks=[""]), dict(result=digest(b""))):
            with self.assertRaises(ValueError):
                apply(b"abc", {**patch, **changes})

    def test_release(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            src, edited, out = [root / n for n in ("src", "target", "installed")]
            for path in (src, edited, out):
                path.mkdir()
                (path / "game").mkdir()
                (path / "game/first.dat").write_bytes(b"abc")
                (path / "second.dat").write_bytes(b"unchanged")
            (edited / "game/first.dat").write_bytes(b"new")
            (edited / "second.dat").write_bytes(b"longer")
            (out / "progress.sav").write_bytes(b"player")
            patch = root / "patch.json"
            pack(src, edited, ["game/first.dat", "second.dat"], patch)
            for revert in (False, False, True, True):
                install(src, patch, out, restore=revert)
                self.assertEqual((out / "game/first.dat").read_bytes(), b"abc" if revert else b"new")
                self.assertEqual((out / "progress.sav").read_bytes(), b"player")
            (out / "second.dat").write_bytes(b"custom")
            with self.assertRaisesRegex(ValueError, "modified"):
                install(src, patch, out)
            self.assertEqual((out / "game/first.dat").read_bytes(), b"abc")
            for name in ("", "./game", "../src", "C:/X", "/X", "AUX", "none", "a:b", "a.", "nosuch"):
                with self.assertRaises(AdapterError):
                    source_path(src, name)
