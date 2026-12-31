"""Round-trip and offset tests for prose/structure separation."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import skill

tool = skill("localize-game-text-two-pass", "text_structure")


class TextStructureTests(unittest.TestCase):
    def test_plain_prose_and_punctuation_survive_exact_roundtrip(self):
        source = "「本当？」{name}……★\r\n次の行。\x1f"
        structure = tool.split_text(source, record_id="line", symbols=["★"])
        self.assertEqual(structure["plain_text"], "「本当？」……次の行。")
        self.assertEqual(tool.restore_text(structure, structure["plain_text"])["text"], source)
        self.assertEqual(tool.split_text("音楽♪、50％。")["plain_text"], "音楽♪、50％。")

    def test_offsets_exclude_removed_items_and_overflow_appends_in_order(self):
        structure = tool.split_text("AB<wait>CD★EF\n", symbols=["★"])
        self.assertEqual([item["text_offset"] for item in structure["items"]], [2, 4, 6])
        restored = tool.restore_text(structure, "甲乙丙")
        self.assertEqual(restored["text"], "甲乙<wait>丙★\n")
        self.assertEqual([item["insert_offset"] for item in restored["placements"]], [2, 3, 3])
        self.assertEqual([item["appended_for_overflow"] for item in restored["placements"]], [False, True, True])

    def test_equal_positions_keep_source_order_without_insertion_shift(self):
        structure = tool.split_text("<a><b>AB</b></a>")
        self.assertEqual(tool.restore_text(structure, "甲")["text"], "<a><b>甲</b></a>")
        self.assertEqual(tool.restore_text(structure, "")["text"], "<a><b></b></a>")

    def test_longer_translation_uses_saved_offset_not_new_end(self):
        structure = tool.split_text("AB<wait>")
        self.assertEqual(tool.restore_text(structure, "甲乙丙丁")["text"], "甲乙<wait>丙丁")

    def test_offsets_are_unicode_codepoints_not_bytes_or_utf16(self):
        structure = tool.split_text("A🙂<wait>B")
        self.assertEqual(structure["items"][0]["text_offset"], 2)
        self.assertEqual(tool.restore_text(structure, "甲🙂乙")["text"], "甲🙂<wait>乙")

    def test_explicit_parser_spans_and_no_normalization(self):
        source = "e\u0301※甲"
        structure = tool.split_text(source, spans=[{"start": 2, "end": 3, "kind": "symbol"}])
        self.assertEqual(structure["plain_text"], "e\u0301甲")
        self.assertEqual(tool.restore_text(structure, structure["plain_text"])["text"], source)

    def test_invalid_spans_and_empty_matchers_are_rejected(self):
        for spans in (
            [{"start": True, "end": 2}],
            [{"start": 2, "end": 2}],
            [{"start": -1, "end": 1}],
            [{"start": 0, "end": 9}],
            [{"start": 0, "end": 2}, {"start": 1, "end": 3}],
        ):
            with self.subTest(spans=spans), self.assertRaises(ValueError):
                tool.split_text("ABC", spans=spans)
        with self.assertRaises(ValueError):
            tool.split_text("ABC", pattern="")

    def test_tampered_map_is_rejected_even_with_recomputed_digest(self):
        structure = tool.split_text("AB<wait>CD")
        broken = copy.deepcopy(structure)
        broken["items"][0]["text_offset"] = 100
        with self.assertRaises(ValueError):
            tool.restore_text(broken, "甲")
        broken["structure_sha256"] = tool.fingerprint({k: v for k, v in broken.items() if k != "structure_sha256"})
        with self.assertRaises(ValueError):
            tool.restore_text(broken, "甲")

    def test_plain_guard_rejects_regenerated_structure(self):
        for value in ("甲{name}", "甲\n", "甲★"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tool.ensure_plain(value, symbols=["★"])

    def test_cli_preserves_source_and_outputs_restoration_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, structure, plain = root / "source.json", root / "structure.json", root / "plain.txt"
            source.write_text(json.dumps({"id": "1", "source_text": "AB<wait>CD"}), encoding="utf-8")
            before = source.read_bytes()
            script = Path(tool.__file__)
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(script),
                    "split",
                    "--input",
                    str(source),
                    "--out",
                    str(structure),
                    "--plain-out",
                    str(plain),
                ],
                capture_output=True,
                check=True,
            )
            reviewed, output, report = root / "reviewed.txt", root / "output.txt", root / "report.json"
            reviewed.write_bytes("甲".encode("utf-8"))
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(script),
                    "restore",
                    "--structure",
                    str(structure),
                    "--reviewed-text",
                    str(reviewed),
                    "--out",
                    str(output),
                    "--report",
                    str(report),
                ],
                capture_output=True,
                check=True,
            )
            self.assertEqual(output.read_text(encoding="utf-8"), "甲<wait>")
            self.assertTrue(json.loads(report.read_text(encoding="utf-8"))["placements"][0]["appended_for_overflow"])
            self.assertEqual(source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
