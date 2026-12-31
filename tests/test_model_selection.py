# SPDX-License-Identifier: GPL-2.0-only
"""Distinct CSV windows, scene preflight and local inference with synthetic responses."""

import json
from contextlib import redirect_stderr
from io import StringIO
from typing import Any
from unittest.mock import patch

from helpers import ExchangeFixture, dump, edit_csv, gaps, term_data, tm
from helpers import local_model as lm


class SelectedModel(ExchangeFixture):
    def setUp(self):
        super().setUp()
        self.requests: list[dict[str, Any]] = []
        self.enterContext(redirect_stderr(StringIO()))
        self.enterContext(patch.object(lm, "call_local", side_effect=self.send))
        self.csv = self.batch / "translations.csv"
        self.out = self.root / "output"
        items: list[dict[str, Any]] = []
        body = bytearray()
        for i in range(8):
            raw = f"Line {i}".encode()
            items.append(
                dict(
                    id=f"id{i}",
                    kind="text",
                    name="line",
                    offset=len(body),
                    length=len(raw),
                    raw_hex=raw.hex(),
                    scene="intro",
                    speaker="A",
                    addressee="B",
                    original_text=raw.decode(),
                    codec="utf-8",
                )
            )
            body.extend(raw)
            if i == 1:
                items.append(dict(id="ctrl", kind="control", offset=len(body), name="wait", length=1, raw_hex="00"))
                body.append(0)
        (self.root / "T").write_bytes(body)
        self.game = tm.create(dict(adapter_id="ex", files=[dict(file="T", records=items)]), self.root)
        self.texts = [r for f, r in tm.text_records(self.game)]
        self.glossary = term_data()
        self.glossary["terms"] += [{"id": str(i), "source": f"Line {i}", "status": "pending"} for i in range(8)]
        self.game["context"] = {"character_bible": {"A": "one", "B": "two", "C": "three"}}

    def send(self, url, payload, **options):
        self.assertNotIn("full_text", payload["messages"][0]["content"])
        msg = json.loads(payload["messages"][1]["content"])
        self.assertNotIn("full_text", msg)
        self.requests.append(msg)
        items = [dict(id=r["id"], translation="好") for r in msg["targets"]]
        return {
            "model": "m",
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"translations": items})}}],
        }

    def refresh(self, layout="full"):
        dump(self.master, self.game)
        dump(self.terms, self.glossary)
        self.export(csv_layout=layout, handoff_options={"allow_localized_adaptation": False})

    def run_model(self, mode="window", **options):
        return lm.generate(self.batch, self.csv, self.out, model="m", context_mode=mode, **options)

    def test_window_reads_complete_master_even_for_reordered_csv_gaps(self):
        for i, row in enumerate(self.texts):
            if i not in (2, 6):
                row["translation_final"] = "已完成"
        self.game["context"]["edges"] = [
            dict(from_id="id2", to_id="id6", confirmed=True),
            dict(from_id="id2", to_id="id7", confirmed=False),
        ]
        self.refresh()
        edit_csv(self.csv, lambda rows: rows.reverse())
        self.run_model(window_before=1, window_after=2)
        self.assertEqual(len(self.requests), 2)
        a = self.requests[0]
        self.assertEqual([x["id"] for x in a["context_rows"]], ["id1", "id2"])
        self.assertEqual([x["id"] for x in a["linked_rows"]], ["id6"])
        self.assertEqual(a["context_rows"][0]["translation_final"], "已完成")
        self.assertEqual([x["id"] for x in a["terminology"]["terms"]], ["1", "2", "6"])
        self.assertEqual(a["context"]["character_bible"], {"A": "one", "B": "two"})
        self.assertEqual(a["controls"][0]["id"], "ctrl")
        evidence = tm.read_json(self.out / "run.json")
        self.assertEqual(evidence["batches"][0]["context"]["unresolved_edges"][0]["to_id"], "id7")
        self.assertFalse(evidence["full_read_evidence"])
        self.assertEqual(len(tm.read_json(self.out / "plain-review.json")["full_text"]), 8)
        meta, _ = gaps.load_batch(self.batch)
        rows = gaps.read_csv(self.out / "translations.csv", meta)
        self.assertEqual([r["id"] for r in rows], ["id6", "id2"])
        self.assertTrue(all(r["decision"] == "pending" for r in rows))

    def test_cache_follows_selected_input_and_role(self):
        for i, row in enumerate(self.texts):
            if i not in (2, 6):
                row["translation_final"] = "完成"
        self.refresh("minimal")
        self.run_model(batch_items=1, window_before=1, window_after=1)
        self.texts[3]["speaker"] = "C"
        self.refresh("minimal")
        self.run_model(batch_items=1, window_before=1, window_after=1)
        self.assertEqual(len(self.requests), 3)
        self.assertEqual([s["reused"] for s in tm.read_json(self.out / "run.json")["batches"]], [False, True])
        self.assertTrue((self.out / "decisions.json").is_file())

    def test_group_cannot_split_and_overflow_cannot_send_any_batch(self):
        self.texts[6]["metadata"] = {"semantic_group": "quote"}
        self.texts[7]["metadata"] = {"semantic_group": "quote"}
        self.refresh()
        with self.assertRaisesRegex(ValueError, "semantic group"):
            self.run_model(batch_items=1)
        with self.assertRaisesRegex(ValueError, "exceeds"):
            self.run_model(max_input_chars=100)
        self.assertEqual(self.requests, [])
        self.run_model(batch_items=3, window_before=0, window_after=0)
        self.assertEqual([len(m["targets"]) for m in self.requests], [3, 3, 2])
        self.assertEqual(len(self.requests[-1]["context_rows"]), 2)

    def test_budget_reduces_only_optional_neighbors_then_splits_targets(self):
        self.refresh()
        smallest = self.run_model(preflight_only=True, batch_items=1, window_before=0, window_after=0)["preflight"]
        self.run_model(max_input_chars=smallest["peak_input_chars"])
        self.assertEqual(len(self.requests), 8)
        self.assertEqual([x["targets"][0]["id"] for x in self.requests], [r["id"] for r in self.texts])
        self.assertTrue(all(len(x["context_rows"]) == 1 for x in self.requests))
        info = tm.read_json(self.out / "run.json")
        self.assertTrue(all(item["remaining_chars"] >= 0 for item in info["batches"]))

    def test_scene_is_not_trimmed(self):
        self.texts[-1]["scene"] = "next"
        self.game["context"] = {}
        self.refresh()
        self.run_model("scene", batch_items=2)
        self.assertEqual([len(m["context_rows"]) for m in self.requests], [7, 7, 7, 7, 1])
        with self.assertRaisesRegex(ValueError, "scene text exceeds"):
            self.run_model("scene", max_input_chars=100)
        self.assertEqual(len(self.requests), 5)

    def test_control_runs_and_no_pending_work(self):
        from model_requests import adjacent_controls

        controls = adjacent_controls(
            {
                "files": [
                    {
                        "file": "A",
                        "records": [
                            {"kind": "control", "id": "a"},
                            {"kind": "text", "id": "b"},
                            {"kind": "expression", "id": "c"},
                        ],
                    }
                ]
            }
        )
        self.assertEqual([r["id"] for r in controls["b"]], ["a"])
        for row in self.texts:
            row["translation_final"] = "已完成"
        self.refresh()
        self.assertEqual(self.run_model()["translated"], 0)
        self.assertEqual(self.requests, [])

    def test_120_synthetic_groups_have_exact_targets_without_claiming_language_quality(self):
        from helpers import fixture

        # 20 each: short, long, injected name, fork, cross-file link, character register.
        inputs = [
            f"{text} {i}"
            for text in ("Wait!", "long " * 20, "Hi {name}", "Which?", "Across", "Captain")
            for i in range(20)
        ]
        self.game = fixture(self.root, inputs)
        self.texts = [r for _, r in tm.text_records(self.game)]
        for i, row in enumerate(self.texts):
            row["speaker"] = "A" if i % 2 else "B"
            row["metadata"] = {"case": i // 20, "addressee": "B" if i % 2 else "A"}
        edges = [dict(from_id=f"f{i}:text", to_id=f"f{i + 20}:text", confirmed=True) for i in range(60, 80)]
        self.game["context"] = {
            "edges": edges
            + [dict(from_id=f"f{i}:text", to_id=f"f{i - 10}:text", confirmed=False) for i in range(60, 80)]
        }
        self.refresh("minimal")
        self.run_model()
        self.assertEqual(len(self.requests), 120)
        self.assertEqual([q["targets"][0]["id"] for q in self.requests], [r["id"] for r in self.texts])
        self.assertFalse(any("{name}" in q["targets"][0]["original_text"] for q in self.requests))
        self.assertTrue(all(len(q["linked_rows"]) == 1 for q in self.requests[60:100]))
        self.assertTrue(all(len(q["context_rows"]) == 1 for q in self.requests))
        self.assertEqual(self.run_model()["translated"], 120)
        self.assertEqual(len(self.requests), 120)
        self.assertFalse(tm.read_json(self.out / "run.json")["full_read_evidence"])
