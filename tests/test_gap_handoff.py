# SPDX-License-Identifier: GPL-2.0-only
"""Project-specific gap handoffs must stay bound to their actual source and batch."""
import copy

from test_translation_exchange import ExchangeFixture, gaps, suite
from test_run_options import SKILLS, cli, dump, options


class HandoffTests(ExchangeFixture):
    def test_export_writes_project_handoff_with_actual_scope_and_bound_notes(self):
        self.data["files"][1]["records"][1]["locked"] = True
        last = self.data["files"][2]["records"][1]
        last["translation_final"] = last["original_text"]
        dump(self.master, self.data)
        notes = self.root / "项目说明.md"
        notes.write_bytes(b"\xef\xbb\xbf" + "本项目保留原有称谓；两条分支分别核对。\n".encode("utf-8"))
        before = self.master.read_bytes()
        result = self.export(project_name="游戏 A `DOS/NE`", handoff_notes=notes, include_suspects=True, target_field="translation_draft")
        self.assertEqual(result["exported"], 2)
        self.assertEqual(len(result["blocked"]), 1)
        self.assertEqual(result["handoff"], str(self.batch / "HANDOFF.md"))
        meta, context = gaps.load_batch(self.batch)
        self.assertEqual(meta["handoff"]["project_name"], "游戏 A `DOS/NE`")
        self.assertEqual(set(meta["handoff"]["documents"]), {"HANDOFF.md", "scan.json", "project-notes.md"})
        self.assertEqual((self.batch / "project-notes.md").read_bytes(), notes.read_bytes())
        document = (self.batch / "HANDOFF.md").read_text(encoding="utf-8")
        for value in (meta["manifest_sha256_at_export"], meta["source_fingerprint"], meta["terminology_fingerprint"],
                      "translation_draft", "游戏 A `DOS/NE`", "导出 2 条", "缺少终稿 2 条", "疑似项 1 条"):
            self.assertIn(value, document)
        self.assertIn("full-source-extraction-incomplete", document)
        self.assertNotIn(str(self.root), document)
        self.assertEqual(len(context["full_text"]), 3)
        self.assertTrue(all(row["decision"] == "pending" for row in gaps.read_csv(self.batch / "translations.csv", meta)))
        self.assertEqual(self.master.read_bytes(), before)

    def test_edited_handoff_documents_stop_import_before_mainline_write(self):
        notes = self.root / "notes.md"; notes.write_text("Project context", encoding="utf-8")
        self.export(handoff_notes=notes); self.accept()
        before = self.master.read_bytes()
        for name in ("HANDOFF.md", "project-notes.md", "scan.json"):
            with self.subTest(name=name):
                path = self.batch / name; original = path.read_bytes()
                path.write_bytes(original + b"changed")
                with self.assertRaisesRegex(ValueError, "handoff document changed"):
                    gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
                self.assertEqual(self.master.read_bytes(), before)
                path.write_bytes(original)
        self.assertTrue(gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)["applied"])

    def test_notes_are_snapshots_and_project_labels_cannot_override_source_identity(self):
        notes = self.root / "notes.md"; notes.write_text("Project A context", encoding="utf-8")
        self.export(project_name="A", handoff_notes=notes); self.accept()
        other_data = copy.deepcopy(self.data); other_data["adapter_id"] = "other-project-adapter-v2"
        other_master = dump(self.root / "other-master.json", other_data)
        notes.write_text("Project B context", encoding="utf-8")
        other_batch = self.root / "other-batch"
        gaps.export_batch(other_master, self.terms, other_batch, project_name="B", handoff_notes=notes)
        self.assertEqual((self.batch / "project-notes.md").read_text(), "Project A context")
        self.assertEqual((other_batch / "project-notes.md").read_text(), "Project B context")
        self.assertNotIn("other-master.json", (self.batch / "HANDOFF.md").read_text(encoding="utf-8"))
        before = other_master.read_bytes()
        with self.assertRaisesRegex(ValueError, "source/adapter/context identity"):
            gaps.import_batch(other_master, self.batch, self.batch / "translations.csv", self.terms)
        self.assertEqual(other_master.read_bytes(), before)

    def test_configured_export_reuses_project_name_review_scope_and_notes_identity(self):
        notes = self.root / "notes.md"; notes.write_text("使用已批准术语。", encoding="utf-8")
        configs = {}
        for name in ("translate-pc98-text", "build-pc98-release"):
            context = {"handoff_notes": notes.name} if name == "translate-pc98-text" else {}
            configs[name] = str(dump(self.root / (name + ".json"), {"format": options.CONFIG_FORMAT,
                "skill": name, "options": {"gap_project_name": "module default"}, "context": context}))
        project = dump(self.root / "project.json", {"format": options.PROJECT_FORMAT, "skills": configs,
            "run_options": {"translation_subagents": False, "skip_second_pass_and_review": True, "allow_runtime_checks": False},
            "translation_options": {"gap_project_name": "本次游戏", "target_language": "繁體中文"}})
        resolved = options.resolve(project)
        for name in configs:
            self.assertEqual(resolved[name]["options"]["gap_project_name"], "本次游戏")
        receipt = dump(self.root / "confirmed.json", {"format": options.RECEIPT_FORMAT, "decision": "Synthetic test choice", "skills": resolved})
        tool = SKILLS / "translate-pc98-text/scripts/translation_gaps.py"
        args = ("export", "--manifest", self.master, "--terminology", self.terms, "--handoff-notes", notes,
                "--config", project, "--confirmation", receipt)
        cli(tool, *args, "--out-dir", self.batch)
        meta, _ = gaps.load_batch(self.batch)
        self.assertEqual(meta["handoff"]["project_name"], "本次游戏")
        self.assertTrue(meta["handoff"]["settings"]["skip_second_pass_and_review"])
        self.assertFalse(meta["handoff"]["settings"]["translation_subagents"])
        document = (self.batch / "HANDOFF.md").read_text(encoding="utf-8")
        self.assertIn("繁體中文", document)
        self.assertIn("draft-only/unreviewed", document)
        self.assertNotIn("由与初翻不同的独立校对子代理", document)
        self.assertNotIn("review-context --manifest", document)
        notes.write_text("已改变的项目要求", encoding="utf-8")
        cli(tool, *args, "--out-dir", self.root / "stale", expected=2)
        self.assertFalse((self.root / "stale").exists())

    def test_empty_exports_invalid_notes_and_legacy_batches_remain_explicit(self):
        for _, row in suite.tm.text_records(self.data):
            row["translation_final"] = "Complete {NAME}" if "{NAME}" in row["original_text"] else "Complete"
        dump(self.master, self.data)
        result = self.export()
        self.assertEqual(result["exported"], 0)
        self.assertIn("本批没有可导出的待处理行", (self.batch / "HANDOFF.md").read_text(encoding="utf-8"))
        meta, _ = gaps.load_batch(self.batch)
        meta.pop("handoff")
        meta["batch_id"] = suite.tm.fingerprint({key: value for key, value in meta.items() if key != "batch_id"})
        dump(self.batch / "batch.json", meta)
        (self.batch / "HANDOFF.md").unlink()
        self.assertEqual(gaps.load_batch(self.batch)[0], meta)
        notes = self.root / "bad.md"; notes.write_bytes(b"binary\0notes")
        for kwargs in ({"handoff_notes": notes}, {"project_name": "bad\nname"}, {"project_name": " "}):
            with self.assertRaises(ValueError):
                gaps.export_batch(self.master, self.terms, self.root / "invalid", **kwargs)
            self.assertFalse((self.root / "invalid").exists())


if __name__ == "__main__":
    import unittest
    unittest.main()
