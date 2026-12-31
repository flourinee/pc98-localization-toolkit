# SPDX-License-Identifier: GPL-2.0-only
import csv
import tempfile
import unittest
from pathlib import Path

from helpers import SKILLS, cli_run, write_fixture_json


class ContextBatches(unittest.TestCase):
    def test_window_branch_context_voice_and_stable_offsets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, output = root / "text.csv", root / "batches.csv"
            source.write_text(
                "id,file,offset,scene,original_text,speaker,context_before\n"
                "b,f,10,one,B,Bob,\na,f,0x2,one,A,,keep\nc,g,1,two,C,,\n"
            )
            edges = write_fixture_json(root / "edges.json", [{"from_id": "a", "to_id": "c", "condition": "win"}])
            voices = write_fixture_json(root / "voices.json", {"Bob": "quiet"})
            tool = SKILLS / "localize-game-text-two-pass/scripts/make_context_batches.py"
            cli_run(
                tool,
                "--input",
                source,
                "--output",
                output,
                "--batch-size",
                1,
                "--window",
                1,
                "--branch-manifest",
                edges,
                "--character-bible",
                voices,
            )
            with output.open(encoding="utf-8-sig", newline="") as stream:
                a, b, c = list(csv.DictReader(stream))
            self.assertEqual([a["id"], b["id"], c["id"]], ["a", "b", "c"])
            self.assertEqual((a["context_before"], a["context_after"]), ("keep", "[b] Bob: B"))
            self.assertEqual(a["branch_context"], "if win: [c] C")
            self.assertEqual((b["voice_notes"], b["batch_id"], c["context_before"]), ("quiet", "one:002", ""))
            cli_run(tool, "--input", source, "--output", output, "--window", -1, expected=2)
