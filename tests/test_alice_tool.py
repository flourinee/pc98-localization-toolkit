# SPDX-License-Identifier: GPL-2.0-only
import io
import json
import runpy
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from test_alice_archives import ald
from test_alice_qnt import bmp

from pc98_toolkit.formats.archives import read_ald, read_dri
from pc98_toolkit.formats.pms import encode_pms
from pc98_toolkit.formats.qnt import encode_qnt
from pc98_toolkit.formats.raster import Raster
from pc98_toolkit.formats.vsp import decode_vsp, encode_vsp
from pc98_toolkit.formats.zl import decode_zl, encode_zl

SKILL = Path(__file__).resolve().parents[1] / "skills/rebuild-pc98-images"
SCRIPT = SKILL / "scripts/alicesoft_tool.py"
tool = runpy.run_path(str(SCRIPT))


class AliceCLI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.src = self.root / "input"
        self.edits = self.root / "work"
        self.out = self.root / "result"

    def invoke(self, *args, cli=False):
        out = io.StringIO()
        with (
            patch.object(sys, "argv", list(map(str, [SCRIPT, self.src, *args]))),
            redirect_stdout(out),
            redirect_stderr(out),
        ):
            if cli:
                runpy.run_path(str(SCRIPT), run_name="__main__")
            else:
                tool["main"]()
        return json.loads(out.getvalue())

    def test_dri_image_edit(self):
        data = encode_vsp(Raster(8, 2, 4, bytes(16), palette=bytes(48)))
        raw = struct.pack("<3H", 2, 2, 3).ljust(256, b"\0") + data.ljust(256, b"\0")
        self.src.write_bytes(raw)
        cfg = self.root / "config.json"
        options = json.loads((SKILL / "config/defaults.json").read_text("utf-8"))
        options["options"]["allow_empty_table"] = True
        cfg.write_text(json.dumps(options), encoding="utf-8")
        args: tuple[object, ...] = ("--config", cfg, "--archive", "dri")
        self.assertEqual(self.invoke(*args, cli=True)["entries"], 2)
        args += ("--index", 1, "--format", "vsp")
        self.assertEqual(self.invoke(*args, "--export", self.edits)["depth"], 4)
        (self.edits / "pixels.bin").write_bytes(bytes([5]) * 16)
        self.invoke(*args, "--replace", self.edits, "--out", self.out)
        archive = read_dri(self.out.read_bytes(), allow_empty_table=True)
        self.assertEqual(decode_vsp(archive.payload(1)).pixels, bytes([5]) * 16)
        self.assertEqual(self.src.read_bytes(), raw)
        for invalid in (
            ("--no-allow-empty-table",),
            ("--index", -1),
            ("--replace", self.edits),
            ("--replace", self.edits, "--out", self.src),
            ("--replace", self.edits, "--out", self.out),
            ("--replace", self.edits, "--out", self.edits / "x"),
        ):
            with self.assertRaises(SystemExit):
                self.invoke(*args, *invalid)

    def test_raw_ald(self):
        self.src.write_bytes(ald())
        args = ("--archive", "ald", "--index", 1)
        self.invoke(*args, "--export", self.edits)
        (self.edits / "payload.bin").write_bytes(b"edited")
        self.invoke(*args, "--replace", self.edits, "--out", self.out)
        self.assertEqual(read_ald(self.out.read_bytes()).payload(1), b"edited")

    def test_standalone(self):
        for fmt, blob in (
            ("zl", encode_zl(bmp(8))),
            ("pms", encode_pms(Raster(1, 1, 16, b"ab"))),
            ("qnt", encode_qnt(Raster(1, 1, 24, b"", alpha=b"x"))),
        ):
            edit = self.root / fmt
            out = self.root / (fmt + ".out")
            self.src.write_bytes(blob)
            self.invoke("--format", fmt, "--export", edit)
            self.invoke("--format", fmt, "--replace", edit, "--out", out)
            self.assertEqual(out.read_bytes(), blob)
        self.assertEqual(decode_zl((self.root / "zl.out").read_bytes()), bmp(8))
