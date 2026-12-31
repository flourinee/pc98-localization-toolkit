# SPDX-License-Identifier: GPL-2.0-only
import copy
import json
import os
import sys
import unittest
from unittest.mock import patch

from helpers import SKILLS, cli, dump, options

sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
import helpers as suite

sys.path.insert(0, str(SKILLS / "translate-pc98-text/scripts"))
import local_model
import translation_context as context
import translation_gaps as gaps

from helpers import ExchangeFixture, edit_csv


class ExchangeTests(ExchangeFixture):
    def test_scan_separates_missing_suspects_overrides_and_locked_rows(self):
        data = copy.deepcopy(self.data)
        records = [r for _, r in suite.tm.text_records(data)]
        records[0]["locked"] = True
        records[1]["translation_final"] = records[1]["original_text"]
        report = gaps.scan(data)
        self.assertEqual(report["missing"][0]["blocked"], "locked")
        self.assertEqual(report["suspects"][0]["reason"], "same-as-source")
        override = dump(
            self.root / "override.json",
            {
                "overrides": [
                    {
                        "id": records[0]["id"],
                        "source_sha256": suite.tm.digest(records[0]["original_text"].encode()),
                        "expected_translation_sha256": suite.tm.digest(records[0]["original_text"].encode()),
                        "translation_final": "已翻译 {NAME}",
                    }
                ]
            },
        )
        with self.assertRaisesRegex(ValueError, "locked"):
            gaps.scan(data, [override])
        records[0]["locked"] = False
        self.assertTrue(gaps.scan(data, [override])["ok"])
        dump(self.master, data)
        result = self.export(overrides=[override], include_suspects=True)
        self.assertEqual(result["exported"], 1)

    def test_partial_import_preserves_other_mainline_changes_and_is_idempotent(self):
        self.export()
        self.accept()
        current = suite.tm.load(self.master)
        last = list(suite.tm.text_records(current))[-1][1]
        last["translation_final"] = "主线的新改动"
        dump(self.master, current)
        before = self.master.read_bytes()
        preview = gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms, check=True)
        self.assertEqual(preview["changed_ids"], ["f0:text"])
        self.assertEqual(self.master.read_bytes(), before)
        result = gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
        self.assertTrue(result["applied"])
        data = suite.tm.load(self.master)
        self.assertEqual(data["files"][0]["records"][1].get("translation_final"), "Beta {NAME}")
        self.assertEqual(data["files"][2]["records"][1].get("translation_final"), "主线的新改动")
        self.assertEqual(data["files"][1]["records"][1].get("translation_final"), "")
        for before_file, after_file in zip(current["files"], data["files"], strict=True):
            self.assertEqual(
                [r for r in before_file["records"] if r["kind"] != "text"],
                [r for r in after_file["records"] if r["kind"] != "text"],
            )
        saved = self.master.read_bytes()
        again = gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
        self.assertFalse(again["applied"])
        self.assertEqual(again["already_applied"], ["f0:text"])
        self.assertEqual(self.master.read_bytes(), saved)
        self.assertFalse(self.master.with_name("master.json.bak").exists())

    def test_one_conflict_rejects_the_entire_import(self):
        self.export()
        self.accept()
        self.accept("第二句", 1)
        current = suite.tm.load(self.master)
        list(suite.tm.text_records(current))[1][1]["notes"] = "new mainline note"
        dump(self.master, current)
        before = self.master.read_bytes()
        result = gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
        self.assertFalse(result["ok"])
        self.assertEqual(self.master.read_bytes(), before)
        self.assertEqual(suite.tm.load(self.master)["files"][0]["records"][1].get("translation_final"), "")

    def test_last_moment_mainline_edit_is_not_overwritten(self):
        self.export()
        self.accept()
        concurrent = copy.deepcopy(self.data)
        list(suite.tm.text_records(concurrent))[1][1]["notes"] = "Concurrent mainline edit"
        expected = gaps.json_bytes(concurrent)
        atomic = gaps.tm.atomic_json

        def edit_before_write(path, value, **kwargs):
            self.master.write_bytes(expected)
            return atomic(path, value, **kwargs)

        with patch.object(gaps.tm, "atomic_json", side_effect=edit_before_write):
            with self.assertRaisesRegex(ValueError, "manifest changed"):
                gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
        self.assertEqual(self.master.read_bytes(), expected)
        self.assertFalse(self.master.with_name("master.json.tmp").exists())
        self.assertFalse(self.master.with_name("master.json.bak").exists())

    def test_missing_duplicate_identity_and_placeholder_errors_do_not_write(self):
        self.export()
        csv_path = self.batch / "translations.csv"
        original = csv_path.read_bytes()
        for mutation in (
            lambda rows: rows.pop(),
            lambda rows: rows.append(dict(rows[0])),
            lambda rows: rows[0].update(original_text="changed"),
        ):
            csv_path.write_bytes(original)
            edit_csv(csv_path, mutation)
            before = self.master.read_bytes()
            with self.assertRaises(ValueError):
                gaps.import_batch(self.master, self.batch, csv_path, self.terms)
            self.assertEqual(self.master.read_bytes(), before)
        csv_path.write_bytes(original)
        self.accept("missing placeholder")
        before = self.master.read_bytes()
        result = gaps.import_batch(self.master, self.batch, csv_path, self.terms)
        self.assertFalse(result["ok"])
        self.assertEqual(self.master.read_bytes(), before)

    def test_source_or_glossary_revision_changes_reject_the_batch(self):
        self.export()
        self.accept()
        terms = suite.tm.read_json(self.terms)
        terms["version"] = "next"
        dump(self.terms, terms)
        with self.assertRaisesRegex(ValueError, "terminology"):
            gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
        dump(self.terms, suite.term_data())
        current = suite.tm.load(self.master)
        next(suite.tm.text_records(current))[1]["speaker"] = "different"
        dump(self.master, current)
        with self.assertRaisesRegex(ValueError, "source"):
            gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)

    def test_extended_source_qualifiers_are_bound_to_batch_identity(self):
        self.data["adapter_version"] = "fixture-parser-1"
        self.data["files"][0]["consumer"] = {"profile": "dialogue"}
        dump(self.master, self.data)
        self.export()
        self.accept()
        for alter in (
            lambda d: d.update(adapter_version="fixture-parser-2"),
            lambda d: d["files"][0]["consumer"].update(profile="menu"),
        ):
            current = copy.deepcopy(self.data)
            alter(current)
            dump(self.master, current)
            before = self.master.read_bytes()
            with self.assertRaisesRegex(ValueError, "source"):
                gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
            self.assertEqual(self.master.read_bytes(), before)

    def test_full_context_contains_all_text_and_terms_and_does_not_assert_reading(self):
        self.export()
        self.accept()
        out = self.root / "review.json"
        report = gaps.review_context(self.master, self.batch, self.batch / "translations.csv", self.terms, out)
        snapshot = context.validate_context(suite.tm.read_json(out), self.data, suite.tm.read_json(self.terms))
        self.assertEqual(len(snapshot["full_text"]), 3)
        self.assertEqual(snapshot["full_text"][2]["translation_final"], "已完成")
        self.assertEqual(snapshot["terminology"], suite.tm.read_json(self.terms))
        self.assertEqual(snapshot["full_text"][0]["reviewed_text"], "Beta {NAME}")
        self.assertTrue(report["ok"])
        damaged = copy.deepcopy(snapshot)
        damaged["full_text"].pop()
        damaged["snapshot_fingerprint"] = suite.tm.fingerprint(
            {k: v for k, v in damaged.items() if k != "snapshot_fingerprint"}
        )
        with self.assertRaisesRegex(ValueError, "omits"):
            context.validate_context(damaged, self.data)

    def test_full_read_evidence_requires_context_glossary_and_exact_reviewed_text(self):
        data = suite.fixture(self.root, ("Alpha",))
        row = data["files"][0]["records"][1]
        row.update(translation_draft="Beta", translation_final="Beta")
        dump(self.master, data)
        full = context.make_context(data, suite.term_data())
        snapshot = dump(self.root / "full.json", full)
        review = suite.review(row)
        ledger = dump(self.root / "reviews.json", [review])
        report = suite.unified.audit(self.master, self.terms, ledger, require_full_read=True)
        self.assertFalse(report["ok"])
        review.update(
            full_text_read=True,
            terminology_read=True,
            full_read_context={"path": "full.json", "sha256": suite.tm.digest(snapshot.read_bytes())},
        )
        dump(ledger, [review])
        self.assertTrue(
            suite.unified.audit(
                self.master, self.terms, ledger, require_full_read=True, op_report=suite.make_op_report(self.root, data)
            )["ok"]
        )
        review["terminology_read"] = False
        dump(ledger, [review])
        self.assertFalse(suite.unified.audit(self.master, self.terms, ledger, require_full_read=True)["ok"])

    def test_build_and_translation_reuse_typed_local_model_settings(self):
        configs = {}
        for skill in ("translate-pc98-text", "build-pc98-release", "build-pc98-fonts"):
            configs[skill] = str(
                dump(
                    self.root / (skill + ".json"),
                    {"format": options.CONFIG_FORMAT, "skill": skill, "options": {}, "context": {}},
                )
            )
        project = dump(
            self.root / "options.json",
            {
                "format": options.PROJECT_FORMAT,
                "skills": configs,
                "translation_options": {
                    "translation_backend": "local-openai",
                    "local_model": "fixture-model",
                    "local_batch_items": 1,
                },
            },
        )
        entries = options.resolve(project)
        for skill in ("translate-pc98-text", "build-pc98-release"):
            self.assertEqual(entries[skill]["options"]["local_model"], "fixture-model")
            self.assertEqual(entries[skill]["execution_plan"]["translation"]["draft"], "local-model")
        self.assertNotIn("local_model", entries["build-pc98-fonts"]["options"])
        data = suite.tm.read_json(project)
        data["translation_options"]["local_batch_items"] = 0
        dump(project, data)
        with self.assertRaises(options.ToolkitError):
            options.resolve(project)

    def test_configured_gap_cli_applies_accepted_rows_to_mainline(self):
        self.export()
        self.accept()
        config = dump(
            self.root / "config.json",
            {"format": options.CONFIG_FORMAT, "skill": "translate-pc98-text", "options": {}, "context": {}},
        )
        script = SKILLS / "translate-pc98-text/scripts/translation_gaps.py"
        cli(
            script,
            "import",
            "--manifest",
            self.master,
            "--batch",
            self.batch,
            "--csv",
            self.batch / "translations.csv",
            "--terminology",
            self.terms,
            "--config",
            config,
        )
        self.assertEqual(suite.tm.load(self.master)["files"][0]["records"][1].get("translation_final"), "Beta {NAME}")

    def test_configured_full_review_requires_current_reading_evidence_and_protects_inputs(self):
        data = suite.fixture(self.root, ("Alpha",))
        row = data["files"][0]["records"][1]
        row.update(translation_draft="Beta", translation_final="Beta")
        dump(self.master, data)
        config = dump(
            self.root / "config.json",
            {
                "format": options.CONFIG_FORMAT,
                "skill": "translate-pc98-text",
                "options": {"require_full_read": True, "op_report": str(suite.make_op_report(self.root, data))},
                "context": {},
            },
        )
        scripts = SKILLS / "translate-pc98-text/scripts"
        snapshot = self.root / "full-context.json"
        prepared = cli(
            scripts / "prepare_full_context.py",
            "--manifest",
            self.master,
            "--terminology",
            self.terms,
            "--out",
            snapshot,
            "--config",
            config,
        )
        self.assertTrue(json.loads(prepared.stdout)["ok"])
        review = suite.review(row)
        ledger = dump(self.root / "ledger.json", [review])
        report_path = self.root / "audit.json"

        def audit(expected=0, report=report_path):
            return cli(
                scripts / "audit_translation.py",
                "--manifest",
                self.master,
                "--terminology",
                self.terms,
                "--ledger",
                ledger,
                "--report",
                report,
                "--config",
                config,
                expected=expected,
            )

        audit(expected=1)
        self.assertEqual(suite.tm.read_json(report_path)["full_read_evidence"]["missing"], [row["id"]])
        review.update(
            full_text_read=True,
            terminology_read=True,
            full_read_context={"path": snapshot.name, "sha256": suite.tm.digest(snapshot.read_bytes())},
        )
        dump(ledger, [review])
        audit()
        report = suite.tm.read_json(report_path)
        self.assertTrue(report["review_complete"])
        self.assertTrue(report["full_read_required"])
        original = snapshot.read_bytes()
        audit(expected=2, report=snapshot)
        self.assertEqual(snapshot.read_bytes(), original)
        snapshot.write_bytes(original + b"\n")
        audit(expected=1)
        self.assertFalse(suite.tm.read_json(report_path)["full_read_evidence"]["ok"])
        snapshot.write_bytes(original)
        changed_terms = suite.term_data()
        changed_terms["version"] = "new"
        dump(self.terms, changed_terms)
        audit(expected=1)
        self.assertIn(
            "terminology is stale", suite.tm.read_json(report_path)["full_read_evidence"]["invalid"][0]["error"]
        )
        dump(self.terms, suite.term_data())
        row["translation_final"] = "Beta!"
        dump(self.master, data)
        review["translation_sha256"] = suite.tm.digest(b"Beta!")
        dump(ledger, [review])
        audit(expected=1)
        self.assertIn(
            "reviewed candidate", suite.tm.read_json(report_path)["full_read_evidence"]["invalid"][0]["error"]
        )


class LocalModelTests(ExchangeFixture):
    def export(self, **kwargs):
        kwargs.setdefault("handoff_options", {"allow_localized_adaptation": False})
        return super().export(**kwargs)

    def test_resume_only_reuses_matching_validated_batches(self):
        self.export()
        base, requests = self.server()
        out = self.root / "results"
        for _ in range(2):
            local_model.generate(
                self.batch, self.batch / "translations.csv", out, base=base, model="fixture-model", batch_items=1
            )
        self.assertEqual(len(requests), 2)
        (out / "response-0001.json").write_bytes(b"changed")
        local_model.generate(
            self.batch, self.batch / "translations.csv", out, base=base, model="fixture-model", batch_items=1
        )
        self.assertEqual(len(requests), 3)

    def test_key_requires_secure_transport_and_http_error_has_detail(self):
        from email.message import Message
        from io import BytesIO
        from typing import Any
        from urllib.error import HTTPError

        args: dict[str, Any] = dict(timeout=1, retries=0, max_response_bytes=1024, api_key="example-key")
        from urllib import request

        with patch.object(request, "build_opener") as opener:
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                local_model.call_local("http://example.invalid", {}, **args)
            opener.return_value.open.assert_not_called()
            opener.return_value.open.side_effect = HTTPError(
                "url", 400, "bad", Message(), BytesIO(b"invalid model example-key")
            )
            with self.assertRaisesRegex(ValueError, r"400: invalid model \[redacted\]"):
                local_model.call_local("http://[::1]", {}, **args)

    def test_short_http_body_retries_without_publishing_candidates(self):
        self.export()
        base, requests = self.server(declared_extra=10)
        out = self.root / "short"
        with patch("time.sleep"), self.assertRaisesRegex(ValueError, "2 attempt"):
            local_model.generate(
                self.batch, self.batch / "translations.csv", out, base=base, model="fixture-model", retries=1
            )
        self.assertEqual(len(requests), 2)
        self.assertFalse((out / "translations.csv").exists())

    def test_loopback_model_gets_full_text_each_time_and_never_approves_or_writes_mainline(self):
        self.export()
        before = self.master.read_bytes()
        base, requests = self.server()
        with patch.object(os, "environ", dict(os.environ, PC98_TEST_LOCAL_KEY="synthetic-secret")):
            result = local_model.generate(
                self.batch,
                self.batch / "translations.csv",
                self.root / "model",
                base=base,
                model="fixture-model",
                batch_items=1,
                api_key_env="PC98_TEST_LOCAL_KEY",
            )
        self.assertEqual(result["translated"], 2)
        self.assertEqual(self.master.read_bytes(), before)
        self.assertEqual(len(requests), 2)
        for path, payload, auth in requests:
            content = json.loads(payload["messages"][1]["content"])
            self.assertEqual(path, "/v1/chat/completions")
            self.assertEqual(len(content["full_text"]), 3)
            self.assertEqual(content["terminology"], suite.term_data())
            self.assertEqual(auth, "Bearer synthetic-secret")
        for path in (self.root / "model").glob("*.json"):
            self.assertNotIn("synthetic-secret", path.read_text(encoding="utf-8"))
        meta, _ = gaps.load_batch(self.batch)
        rows = gaps.read_csv(self.root / "model/translations.csv", meta)
        self.assertTrue(all(r["decision"] == "pending" for r in rows))

    def test_truncated_response_is_not_exported_or_merged(self):
        self.export()
        before = self.master.read_bytes()

        def truncate(value):
            value["choices"][0]["finish_reason"] = "length"
            return value

        base, _ = self.server(truncate)
        with self.assertRaisesRegex(ValueError, "truncated"):
            local_model.generate(
                self.batch, self.batch / "translations.csv", self.root / "failed", base=base, model="fixture-model"
            )
        self.assertFalse((self.root / "failed/translations.csv").exists())
        self.assertEqual(suite.tm.read_json(self.root / "failed/run.json")["status"], "failed")
        self.assertEqual(self.master.read_bytes(), before)

    def test_configured_model_and_release_cli_reuse_choices_without_waiving_review(self):
        self.export()
        base, requests = self.server()
        configs = {
            name: str(
                dump(
                    self.root / (name + ".json"),
                    {"format": options.CONFIG_FORMAT, "skill": name, "options": {}, "context": {}},
                )
            )
            for name in ("translate-pc98-text", "build-pc98-release")
        }
        project = dump(
            self.root / "project-options.json",
            {
                "format": options.PROJECT_FORMAT,
                "skills": configs,
                "translation_options": {
                    "translation_backend": "local-openai",
                    "local_api_base": base,
                    "local_model": "fixture-model",
                    "local_batch_items": 1,
                    "local_json_mode": False,
                    "allow_localized_adaptation": False,
                },
            },
        )
        script = SKILLS / "translate-pc98-text/scripts/local_model.py"
        args = (
            "--batch",
            self.batch,
            "--csv",
            self.batch / "translations.csv",
            "--out-dir",
            self.root / "configured",
            "--config",
            project,
        )
        cli(script, *args, "--backend", "agent", expected=2)
        self.assertEqual(requests, [])
        self.assertFalse((self.root / "configured").exists())
        result = json.loads(cli(script, *args).stdout)
        self.assertTrue(result["ok"])
        self.assertEqual(len(requests), 2)
        self.assertTrue(all("response_format" not in payload for _, payload, _ in requests))
        manifest = self.root / "release.json"
        cli(
            SKILLS / "build-pc98-release/scripts/project_manifest.py",
            "init",
            "--manifest",
            manifest,
            "--name",
            "fixture",
            "--config",
            project,
        )
        created = suite.tm.read_json(manifest)
        self.assertEqual(created["project"]["translation_options"]["local_model"], "fixture-model")
        self.assertEqual(created["stages"]["translation_gaps"]["depends_on"], ["review"])
        self.assertEqual(created["stages"]["font"]["depends_on"], ["translation_gaps"])
        self.assertTrue(
            options.resolve(project)["translate-pc98-text"]["execution_plan"]["translation"]["review_required"]
        )

    def test_context_limit_and_invalid_endpoint_fail_before_requests(self):
        self.export()
        base, requests = self.server()
        with self.assertRaisesRegex(ValueError, "full text"):
            local_model.generate(
                self.batch,
                self.batch / "translations.csv",
                self.root / "large",
                base=base,
                model="fixture-model",
                max_input_chars=50,
            )
        self.assertEqual(requests, [])
        self.assertFalse((self.root / "large").exists())
        for endpoint in ("ftp://example.com/v1", "http://127.0.0.1:1234/v1?token=x", "http://127.0.0.1:1234/v1#frag"):
            with self.assertRaises(ValueError):
                local_model.endpoint_url(endpoint)

    def test_missing_ids_placeholder_loss_and_refusals_are_rejected(self):
        targets = [{"id": "one", "original_text": "Alpha {NAME}"}, {"id": "two", "original_text": "Beta"}]

        def reply(items):
            return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"translations": items})}}]}

        for items in (
            [{"id": "one", "translation": "A {NAME}"}],
            [{"id": "one", "translation": "A"}, {"id": "two", "translation": "B"}],
            [{"id": "one", "translation": "A {NAME}"}, {"id": "one", "translation": "B"}],
        ):
            with self.assertRaises(ValueError):
                local_model.decode_reply(reply(items), targets, "fixture-model")
        refused = {"choices": [{"finish_reason": "stop", "message": {"refusal": "cannot complete"}}]}
        with self.assertRaises(ValueError):
            local_model.decode_reply(refused, targets, "fixture-model")


if __name__ == "__main__":
    unittest.main()
