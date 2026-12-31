"""Synthetic plain-translation, proofreading, restoration and import boundaries."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import local_model, skill

restore_text_structure = skill("translate-pc98-text", "restore_text_structure")
import translation_gaps as gaps


class PC98StructureTests(unittest.TestCase):
    def fixture(self, work, source):
        raw = source.encode("utf-8")
        (work / "TEXT.BIN").write_bytes(raw)
        data = gaps.tm.create(
            {
                "adapter_id": "plain-test-v1",
                "files": [
                    {
                        "file": "TEXT.BIN",
                        "records": [
                            {
                                "id": "line",
                                "kind": "text",
                                "offset": 0,
                                "length": len(raw),
                                "raw_hex": raw.hex(),
                                "original_text": source,
                                "codec": "utf-8",
                                "scene": "scene",
                                "speaker": "speaker",
                                "byte_limit": 256,
                            }
                        ],
                    }
                ],
            },
            work,
        )
        manifest, terms = work / "manifest.json", work / "terms.json"
        manifest.write_bytes(gaps.json_bytes(data))
        terms.write_bytes(gaps.json_bytes({"format": "pc98-terminology-v1", "version": "1", "terms": []}))
        return manifest, terms

    def test_full_and_minimal_workflow_preserves_structure_until_after_review(self):
        for layout in ("full", "minimal"):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as temp:
                work = Path(temp)
                source = "先生、{name}はまだ来ません。★\n"
                manifest, terms = self.fixture(work, source)
                before = manifest.read_bytes()
                batch, candidates = work / "batch", work / "candidates"
                gaps.export_batch(
                    manifest, terms, batch, csv_layout=layout, handoff_options={"allow_localized_adaptation": False}
                )
                quality_path = (
                    Path(__file__).resolve().parents[1]
                    / "skills"
                    / "localize-game-text-two-pass"
                    / "references"
                    / "translation-quality.md"
                )
                quality = quality_path.read_text(encoding="utf-8").partition("\n")[2].strip()
                self.assertIn(quality, (batch / "HANDOFF.md").read_text(encoding="utf-8"))

                def endpoint(url, payload, quality=quality, **kwargs):
                    self.assertIn(quality, payload["messages"][0]["content"])
                    request = json.loads(payload["messages"][1]["content"])
                    self.assertEqual(request["targets"][0]["original_text"], "先生、はまだ来ません。")
                    self.assertEqual(request["full_text"][0]["original_text"], "先生、はまだ来ません。")
                    self.assertNotIn("controls", request)
                    return {
                        "model": "offline",
                        "choices": [
                            {
                                "finish_reason": "stop",
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "translations": [
                                                {"id": "line", "translation": "没来。", "uncertainties": []}
                                            ]
                                        },
                                        ensure_ascii=False,
                                    )
                                },
                            }
                        ],
                    }

                with patch.object(local_model, "call_local", side_effect=endpoint):
                    generated = local_model.generate(
                        batch, batch / "translations.csv", candidates, model="offline", structural_symbols=["★"]
                    )
                self.assertEqual(generated["translation_stage"], "plain-unreviewed")
                self.assertNotIn("reviewed", generated)
                with self.assertRaises(ValueError):
                    gaps.import_batch(manifest, batch, candidates / "translations.csv", terms, check=True)
                with self.assertRaisesRegex(ValueError, "restore plain candidates"):
                    gaps.review_context(
                        manifest, batch, candidates / "translations.csv", terms, work / "final-context.json"
                    )
                meta, _ = gaps.load_batch(batch)
                rows = gaps.read_csv(candidates / "translations.csv", meta)
                self.assertEqual(rows[0]["translation"], "没来。")
                reviewed = work / "reviewed"
                reviewed.mkdir()
                rows[0]["decision"] = "accept"
                gaps.write_csv(reviewed / "translations.csv", rows, meta)
                restored = work / "restored"
                restore_text_structure.restore_batch(
                    batch, reviewed / "translations.csv", candidates / "structures.json", restored
                )
                result = gaps.read_csv(restored / "translations.csv", meta)
                self.assertEqual(result[0]["translation"], "没来。{name}★\n")
                self.assertEqual(result[0]["decision"], "accept")
                self.assertEqual(manifest.read_bytes(), before)
                self.assertTrue(
                    gaps.import_batch(manifest, batch, restored / "translations.csv", terms, check=True)["ok"]
                )
                applied = gaps.import_batch(manifest, batch, restored / "translations.csv", terms)
                self.assertEqual(applied["changed_ids"], ["line"])
                self.assertEqual(
                    gaps.tm.load(manifest)["files"][0]["records"][0].get("translation_final"), "没来。{name}★\n"
                )
                with self.assertRaises(ValueError):
                    restore_text_structure.restore_batch(
                        batch, restored / "translations.csv", candidates / "structures.json", work / "twice"
                    )

    def test_structure_only_target_is_preserved_without_a_model_call(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            manifest, terms = self.fixture(work, "<wait> \n")
            batch, candidates = work / "batch", work / "candidates"
            gaps.export_batch(manifest, terms, batch)
            with patch.object(local_model, "call_local") as call:
                result = local_model.generate(batch, batch / "translations.csv", candidates)
            call.assert_not_called()
            self.assertEqual(result["translated"], 0)
            self.assertEqual(result["structure_only"], 1)
            restored = work / "restored"
            restore_text_structure.restore_batch(
                batch, candidates / "translations.csv", candidates / "structures.json", restored
            )
            meta, _ = gaps.load_batch(batch)
            self.assertEqual(gaps.read_csv(restored / "translations.csv", meta)[0]["translation"], "<wait> \n")

    def test_structure_map_corruption_stops_restoration(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            manifest, terms = self.fixture(work, "<wait>\n")
            batch, candidates = work / "batch", work / "candidates"
            gaps.export_batch(manifest, terms, batch)
            local_model.generate(batch, batch / "translations.csv", candidates)
            path = candidates / "structures.json"
            value = json.loads(path.read_text(encoding="utf-8"))
            value["structures"]["line"]["items"][0]["raw"] = "wrong"
            path.write_bytes(gaps.json_bytes(value))
            with self.assertRaises(ValueError):
                restore_text_structure.restore_batch(batch, candidates / "translations.csv", path, work / "rejected")
            self.assertFalse((work / "rejected").exists())


if __name__ == "__main__":
    unittest.main()
