# SPDX-License-Identifier: GPL-2.0-only
"""Portable checks at the GARbro process boundary. scripts/check_garbro.py uses actual DLLs."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import SKILLS, cli_run, dump
from test_alice_archives import ald

from pc98_toolkit import garbro
from pc98_toolkit.formats.archives import read_ald
from pc98_toolkit.io import digest

TOOL = SKILLS / "rebuild-pc98-images/scripts/garbro.py"


def entries(raw):
    archive = read_ald(raw)
    return [
        {
            "index": i,
            "name": entry.name,
            "size": entry.size,
            "offset": entry.offset,
            "sha256": digest(archive.payload(i)),
        }
        for i, entry in enumerate(archive.entries)
    ]


class GarbroChecks(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root / "original.ald"
        self.source.write_bytes(ald())
        self.destination = self.root / "output"
        self.dlls = self.root / "tools"

    def test_same_length_wrong_member_or_reordered_directory_cannot_certify_ald(self):
        raw = self.source.read_bytes()
        rows = entries(raw)
        result = garbro.verify_ald(raw, rows, 1)
        self.assertEqual(result["checked"], 2)
        self.assertEqual(rows[0]["logical_ids"], [1, 4])
        for wrong in (rows[:-1], rows[::-1], [rows[0], {**rows[1], "sha256": rows[0]["sha256"]}]):
            with self.assertRaisesRegex(ValueError, "ALD"):
                garbro.verify_ald(raw, wrong, 1)

    def test_invalid_directories_are_rejected_before_publication(self):
        raw = ald()
        rows = entries(raw)
        for wrong in (
            rows[:1],
            rows + rows,
            [rows[0], rows[0]],
            [rows[0], {**rows[1], "size": True}],
            [rows[0], {**rows[1], "offset": len(raw)}],
            [rows[0], {**rows[1], "offset": -1}],
        ):
            with self.subTest(wrong=wrong):
                self.catalog(self.root, wrong)
                with self.assertRaises(ValueError):
                    garbro._catalog(self.root / "result.jsonl", len(raw))

    def catalog(self, work, rows):
        records = [{"tag": "ALD", "count": 2}, *rows]
        (work / "result.jsonl").write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf8")

    def test_only_numbered_output_is_published_and_bad_readback_leaves_no_partial_files(self):
        original = self.source.read_bytes()
        rows = entries(original)
        rows[1]["name"] = "../original.ald"

        def feed(command, work, timeout):
            self.catalog(work, rows)
            (work / "data" / "000001.bin").write_bytes(payload)
            (work / "data" / "unexpected.bin").write_bytes(b"unrelated")

        with patch.object(garbro, "_prepare", return_value={}), patch.object(garbro, "_run", side_effect=feed):

            def extract():
                return garbro.read(self.source, self.destination, self.dlls, TOOL, mode="extract", indices=[1])

            payload = b"bad"
            with self.assertRaisesRegex(ValueError, "不一致"):
                extract()
            self.assertFalse(self.destination.exists())
            payload = b"xyz"
            report = extract()
            self.assertEqual(report["outputs"][0]["sha256"], digest(payload))
            self.assertEqual({p.name for p in self.destination.iterdir()}, {"manifest.json", "000001.bin"})
            with self.assertRaisesRegex(ValueError, "新输出目录"):
                extract()
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(list(self.root.glob(".pc98-garbro-*")))

    def test_config_preview_and_explicit_selection_do_not_require_windows(self):
        config = dump(
            self.root / "options.json",
            {
                "format": "pc98-skill-options-v1",
                "skill": "rebuild-pc98-images",
                "options": {"garbro_directory": "tools"},
            },
        )
        args = ["extract", self.source, "--out-dir", self.destination, "--config", config]
        preview = cli_run(TOOL, *args, "--show-options")
        self.assertEqual(Path(json.loads(preview.stdout)["effective"]["options"]["garbro_directory"]), self.dlls)
        for flags in ([], ["--all", "--index", "1"], ["--index", "-1"], ["--index", "1", "--index", "1"]):
            cli_run(TOOL, *args, *flags, expected=2)
        self.assertFalse(self.destination.exists())
