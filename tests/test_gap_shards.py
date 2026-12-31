# SPDX-License-Identifier: GPL-2.0-only
"""Two translators work against the same original while the coordinator still edits other rows."""

import json
import tempfile
import unittest
from pathlib import Path

from helpers import SKILLS, cli, dump, edit_csv, gaps, review, term_data, tm

from pc98_toolkit.audit_review_ledger import load_ledger
from pc98_toolkit.io import read_json

TOOL = SKILLS / "translate-pc98-text/scripts/translation_gaps.py"


class ParallelExchange(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.batch = root / "chapters"
        self.left = self.batch / "shard-001"
        self.right = self.batch / "shard-002"
        self.terms = dump(root / "terms.json", term_data())
        rows = []
        raw = bytearray()
        for i, (scene, line) in enumerate([("boat", "Alpha"), ("boat", "Hello"), ("port", "Alpha"), ("port", "Bye")]):
            rows.append(
                {
                    "id": str(i),
                    "offset": len(raw),
                    "length": len(line),
                    "kind": "text",
                    "scene": scene,
                    "original_text": line,
                    "raw_hex": line.encode().hex(),
                }
            )
            raw.extend(line.encode())
        (root / "story.bin").write_bytes(raw)
        data = tm.create({"adapter_id": "sample", "files": [{"file": "story.bin", "records": rows}]}, root)
        self.master = dump(root / "text.json", data)
        self.args = ["--manifest", self.master, "--terminology", self.terms]
        self.original = self.master.read_bytes()

    def export(self, *extra):
        cli(TOOL, "export", *self.args, "--out-dir", self.batch, "--owner", "Lin", "--owner", "Yu", *extra)

    def fill(self, folder, translator, texts, reviewer="Qian"):
        records = []
        meta, ctx = gaps.load_batch(folder)
        source = {r["id"]: r for r in ctx["full_text"]}
        minimal = meta["csv_layout"] == "minimal"

        def edit(rows):
            for row in rows:
                key = row["id"]
                if key not in texts:
                    continue
                if minimal:
                    row["translation_final"] = texts[key]
                    row["translation_draft"] = texts[key]
                else:
                    row.update(translation=texts[key], decision="accept")
                record = review({**source[key], "translation_final": texts[key]})
                record.update(translation_agent=translator, review_agent=reviewer)
                records.append(record)

        edit_csv(folder / "translations.csv", edit)
        if minimal:
            doc = read_json(folder / "decisions.json")
            for item in doc["decisions"]:
                if item["id"] in texts:
                    item["decision"] = "accept"
            dump(folder / "decisions.json", doc)
        (folder / "reviews.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")

    def merge(self, *extra, expected=0):
        return cli(TOOL, "merge", *self.args, "--batch", self.batch, *extra, expected=expected)

    def test_another_shard_cannot_change_a_reviewed_name_or_write_back_alone(self):
        self.export("--shards", "2")
        self.assertEqual(read_json(self.left / "assignment.json")["ids"], ["0", "1"])
        self.assertEqual(read_json(self.right / "assignment.json")["ids"], ["2", "3"])
        self.fill(self.left, "Lin", {"0": "Beta", "1": "Welcome"})
        self.fill(self.right, "Yu", {"2": "Beto"})
        failure = json.loads(self.merge(expected=1).stdout)
        self.assertEqual(failure["terminology"]["review_candidates"][0]["id"], "2")
        with self.assertRaisesRegex(ValueError, "单片"):
            gaps.import_batch(self.master, self.left, self.left / "translations.csv", self.terms)
        self.assertEqual(self.master.read_bytes(), self.original)
        self.fill(self.right, "Yu", {"2": "Beta"}, reviewer="yu")
        self.assertIn("另一位", self.merge(expected=2).stderr)
        self.fill(self.right, "Yu", {"2": "Beta"})
        edit_csv(self.left / "translations.csv", lambda rows: rows[1].update(translation="Different"))
        self.assertIn("stale_review", self.merge(expected=1).stdout)
        self.assertEqual(self.master.read_bytes(), self.original)
        self.fill(self.left, "Lin", {"0": "Beta", "1": "Welcome"})
        self.merge("--check")
        self.assertEqual(self.master.read_bytes(), self.original)
        data = tm.load(self.master)
        dict((row["id"], row) for _, row in tm.text_records(data))["3"]["translation_final"] = "Goodbye"
        dump(self.master, data)
        log = self.batch / "combined.jsonl"
        self.merge("--ledger-out", log)
        final = self.master.read_bytes()
        self.assertEqual(len(load_ledger(log)), 3)
        self.assertEqual(
            [r["translation_final"] for _, r in tm.text_records(tm.load(self.master))],
            ["Beta", "Welcome", "Beta", "Goodbye"],
        )
        self.merge("--ledger-out", log)
        self.assertEqual(self.master.read_bytes(), final)

    def test_by_scene_minimal_checks_id_ownership_and_protects_context(self):
        self.export("--by-scene", "--csv-layout", "minimal")
        self.fill(self.left, "Lin", {"0": "Beta"})
        self.fill(self.right, "Lin", {"2": "Beta"})
        self.assertIn("译者", self.merge(expected=2).stderr)
        self.fill(self.right, "Yu", {"2": "Beta"})
        first, second = self.left / "translations.csv", self.right / "translations.csv"
        saved = second.read_bytes()
        second.write_bytes(first.read_bytes())
        self.assertIn("shard-002", self.merge(expected=2).stderr)
        second.write_bytes(saved)
        context = self.batch / "full-context.json"
        snapshot = context.read_bytes()
        context.write_bytes(snapshot + b" ")
        self.assertIn("context", self.merge(expected=2).stderr)
        self.assertEqual(self.master.read_bytes(), self.original)
        context.write_bytes(snapshot)
        self.merge()
        self.assertEqual(list(tm.text_records(tm.load(self.master)))[2][1]["translation_draft"], "Beta")

    def test_release_review_snapshot_can_be_created_inside_one_shard_but_not_replace_shared_context(self):
        gaps.export_batch(
            self.master,
            self.terms,
            self.batch,
            shards=2,
            owners=["Lin", "Yu"],
            handoff_options={"require_full_read": True},
        )
        self.fill(self.left, "Lin", {"0": "Beta"})
        shared = self.batch / "full-context.json"
        original = shared.read_bytes()
        csv = self.left / "translations.csv"
        with self.assertRaisesRegex(ValueError, "快照"):
            gaps.review_context(self.master, self.left, csv, self.terms, shared)
        self.assertEqual(shared.read_bytes(), original)
        snapshot = self.left / "read.json"
        result = gaps.review_context(self.master, self.left, csv, self.terms, snapshot)
        self.assertEqual(result["full_text_rows"], 4)
        ledger = self.left / "reviews.jsonl"
        record = json.loads(ledger.read_text(encoding="utf-8"))
        record.update(
            full_text_read=True,
            terminology_read=True,
            full_read_context={"path": snapshot.name, "sha256": result["sha256"]},
        )
        dump(ledger, record)
        self.merge("--check")
        snapshot.write_bytes(snapshot.read_bytes() + b" ")
        self.assertIn("全文阅读", self.merge(expected=1).stdout)
        self.assertEqual(self.master.read_bytes(), self.original)

    def test_late_conflict_in_last_shard_aborts_the_entire_import(self):
        gaps.export_batch(
            self.master,
            self.terms,
            self.batch,
            shards=2,
            owners=["Lin", "Yu"],
            handoff_options={"require_independent_review": False},
        )
        self.fill(self.left, "Lin", {"0": "Beta"}, reviewer="Lin")
        self.fill(self.right, "Yu", {"2": "Beta"}, reviewer="Yu")
        self.merge("--check")
        data = tm.load(self.master)
        list(tm.text_records(data))[2][1]["notes"] = "请保留原称谓"
        dump(self.master, data)
        before = self.master.read_bytes()
        ledger = self.batch / "ledger.json"
        self.assertIn("conflicts", self.merge("--ledger-out", ledger, expected=1).stdout)
        self.assertEqual(self.master.read_bytes(), before)
        self.assertFalse(ledger.exists())
