# SPDX-License-Identifier: GPL-2.0-only
import copy
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from test_run_options import SKILLS, cli, dump, options
sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
import test_pc98_suite as suite
sys.path.insert(0, str(SKILLS / "translate-pc98-text/scripts"))
import translation_gaps as gaps
import translation_context as context
import local_model


def edit_csv(path, edit):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle); fields = reader.fieldnames; rows = list(reader)
    edit(rows)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


class ExchangeFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-exchange-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.data = suite.fixture(self.root, ("Alpha {NAME}", "Second scene", "Already done"))
        records = [r for _, r in suite.tm.text_records(self.data)]
        records[0]["scene"] = "first"; records[1]["scene"] = "second"; records[2]["scene"] = "third"
        records[2].update(translation_draft="已完成", translation_final="已完成")
        self.master = dump(self.root / "master.json", self.data)
        self.terms = dump(self.root / "terms.json", suite.term_data())
        self.batch = self.root / "batch"

    def export(self, **kwargs):
        return gaps.export_batch(self.master, self.terms, self.batch, **kwargs)

    def accept(self, value="Beta {NAME}", index=0):
        edit_csv(self.batch / "translations.csv", lambda rows: rows[index].update(translation=value, decision="accept"))


class ExchangeTests(ExchangeFixture):
    def test_scan_separates_missing_suspects_overrides_and_locked_rows(self):
        data = copy.deepcopy(self.data)
        records = [r for _, r in suite.tm.text_records(data)]
        records[0]["locked"] = True
        records[1]["translation_final"] = records[1]["original_text"]
        report = gaps.scan(data)
        self.assertEqual(report["missing"][0]["blocked"], "locked")
        self.assertEqual(report["suspects"][0]["reason"], "same-as-source")
        override = dump(self.root / "override.json", {"overrides": [{"id": records[0]["id"],
            "source_sha256": suite.tm.digest(records[0]["original_text"].encode()),
            "expected_translation_sha256": suite.tm.digest(records[0]["original_text"].encode()), "translation_final": "已翻译 {NAME}"}]})
        self.assertTrue(gaps.scan(data, [override])["ok"])
        dump(self.master, data)
        result = self.export(overrides=[override], include_suspects=True)
        self.assertEqual(result["exported"], 1)

    def test_partial_import_preserves_other_mainline_changes_and_is_idempotent(self):
        self.export(); self.accept()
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
        self.assertEqual(data["files"][0]["records"][1]["translation_final"], "Beta {NAME}")
        self.assertEqual(data["files"][2]["records"][1]["translation_final"], "主线的新改动")
        self.assertEqual(data["files"][1]["records"][1]["translation_final"], "")
        for before_file, after_file in zip(current["files"], data["files"]):
            self.assertEqual([r for r in before_file["records"] if r["kind"] != "text"], [r for r in after_file["records"] if r["kind"] != "text"])
        saved = self.master.read_bytes()
        again = gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
        self.assertFalse(again["applied"])
        self.assertEqual(again["already_applied"], ["f0:text"])
        self.assertEqual(self.master.read_bytes(), saved)
        self.assertFalse(self.master.with_name("master.json.bak").exists())

    def test_one_conflict_rejects_the_entire_import(self):
        self.export(); self.accept(); self.accept("第二句", 1)
        current = suite.tm.load(self.master)
        current["files"][1]["records"][1]["notes"] = "new mainline note"
        dump(self.master, current); before = self.master.read_bytes()
        result = gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
        self.assertFalse(result["ok"])
        self.assertEqual(self.master.read_bytes(), before)
        self.assertEqual(suite.tm.load(self.master)["files"][0]["records"][1]["translation_final"], "")

    def test_last_moment_mainline_edit_is_not_overwritten(self):
        self.export(); self.accept()
        concurrent = copy.deepcopy(self.data)
        concurrent["files"][1]["records"][1]["notes"] = "Concurrent mainline edit"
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
        csv_path = self.batch / "translations.csv"; original = csv_path.read_bytes()
        for mutation in (lambda rows: rows.pop(), lambda rows: rows.append(dict(rows[0])),
                         lambda rows: rows[0].update(original_text="changed")):
            csv_path.write_bytes(original); edit_csv(csv_path, mutation)
            before = self.master.read_bytes()
            with self.assertRaises(ValueError):
                gaps.import_batch(self.master, self.batch, csv_path, self.terms)
            self.assertEqual(self.master.read_bytes(), before)
        csv_path.write_bytes(original); self.accept("missing placeholder")
        before = self.master.read_bytes()
        result = gaps.import_batch(self.master, self.batch, csv_path, self.terms)
        self.assertFalse(result["ok"])
        self.assertEqual(self.master.read_bytes(), before)

    def test_source_or_glossary_revision_changes_reject_the_batch(self):
        self.export(); self.accept()
        terms = suite.tm.read_json(self.terms); terms["version"] = "next"; dump(self.terms, terms)
        with self.assertRaisesRegex(ValueError, "terminology"):
            gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
        dump(self.terms, suite.term_data())
        current = suite.tm.load(self.master); current["files"][0]["records"][1]["speaker"] = "different"
        dump(self.master, current)
        with self.assertRaisesRegex(ValueError, "source"):
            gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)

    def test_extended_source_qualifiers_are_bound_to_batch_identity(self):
        self.data["adapter_version"] = "fixture-parser-1"
        self.data["files"][0]["consumer"] = {"profile": "dialogue"}
        dump(self.master, self.data)
        self.export(); self.accept()
        for alter in (lambda d: d.update(adapter_version="fixture-parser-2"),
                      lambda d: d["files"][0]["consumer"].update(profile="menu")):
            current = copy.deepcopy(self.data); alter(current); dump(self.master, current)
            before = self.master.read_bytes()
            with self.assertRaisesRegex(ValueError, "source"):
                gaps.import_batch(self.master, self.batch, self.batch / "translations.csv", self.terms)
            self.assertEqual(self.master.read_bytes(), before)

    def test_full_context_contains_all_text_and_terms_and_does_not_assert_reading(self):
        self.export(); self.accept()
        out = self.root / "review.json"
        report = gaps.review_context(self.master, self.batch, self.batch / "translations.csv", self.terms, out)
        snapshot = context.validate_context(suite.tm.read_json(out), self.data, suite.tm.read_json(self.terms))
        self.assertEqual(len(snapshot["full_text"]), 3)
        self.assertEqual(snapshot["full_text"][2]["translation_final"], "已完成")
        self.assertEqual(snapshot["terminology"], suite.tm.read_json(self.terms))
        self.assertEqual(snapshot["full_text"][0]["reviewed_text"], "Beta {NAME}")
        self.assertFalse(report["reviewed"])
        damaged = copy.deepcopy(snapshot); damaged["full_text"].pop()
        damaged["snapshot_fingerprint"] = suite.tm.fingerprint({k: v for k, v in damaged.items() if k != "snapshot_fingerprint"})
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
        review.update(full_text_read=True, terminology_read=True, full_read_context={"path": "full.json", "sha256": suite.tm.digest(snapshot.read_bytes())})
        dump(ledger, [review])
        self.assertTrue(suite.unified.audit(self.master, self.terms, ledger, require_full_read=True,op_report=suite.make_op_report(self.root,data))["ok"])
        review["terminology_read"] = False; dump(ledger, [review])
        self.assertFalse(suite.unified.audit(self.master, self.terms, ledger, require_full_read=True)["ok"])

    def test_build_and_translation_reuse_typed_local_model_settings(self):
        configs = {}
        for skill in ("translate-pc98-text", "build-pc98-release", "build-pc98-fonts"):
            configs[skill] = str(dump(self.root / (skill + ".json"), {"format": options.CONFIG_FORMAT, "skill": skill, "options": {}, "context": {}}))
        project = dump(self.root / "options.json", {"format": options.PROJECT_FORMAT, "skills": configs,
            "translation_options": {"translation_backend": "local-openai", "local_model": "fixture-model", "local_batch_items": 1}})
        entries = options.resolve(project)
        for skill in ("translate-pc98-text", "build-pc98-release"):
            self.assertEqual(entries[skill]["options"]["local_model"], "fixture-model")
            self.assertEqual(entries[skill]["execution_plan"]["translation"]["draft"], "local-model")
        self.assertNotIn("local_model", entries["build-pc98-fonts"]["options"])
        data = suite.tm.read_json(project); data["translation_options"]["local_batch_items"] = 0; dump(project, data)
        with self.assertRaises(ValueError): options.resolve(project)

    def test_configured_gap_cli_applies_accepted_rows_to_mainline(self):
        self.export(); self.accept()
        config = dump(self.root / "config.json", {"format": options.CONFIG_FORMAT, "skill": "translate-pc98-text", "options": {}, "context": {}})
        receipt = dump(self.root / "confirmed.json", {"format": options.RECEIPT_FORMAT, "decision": "Synthetic test choice", "skills": options.resolve(config)})
        script = SKILLS / "translate-pc98-text/scripts/translation_gaps.py"
        cli(script, "import", "--manifest", self.master, "--batch", self.batch, "--csv", self.batch / "translations.csv", "--terminology", self.terms, "--config", config, "--confirmation", receipt)
        self.assertEqual(suite.tm.load(self.master)["files"][0]["records"][1]["translation_final"], "Beta {NAME}")

    def test_configured_full_review_requires_current_reading_evidence_and_protects_inputs(self):
        data = suite.fixture(self.root, ("Alpha",))
        row = data["files"][0]["records"][1]
        row.update(translation_draft="Beta", translation_final="Beta")
        dump(self.master, data)
        config = dump(self.root / "config.json", {"format": options.CONFIG_FORMAT, "skill": "translate-pc98-text", "options": {"require_full_read": True, "op_report":str(suite.make_op_report(self.root,data))}, "context": {}})
        receipt = dump(self.root / "confirmed.json", {"format": options.RECEIPT_FORMAT, "decision": "Synthetic test choice", "skills": options.resolve(config)})
        scripts = SKILLS / "translate-pc98-text/scripts"
        snapshot = self.root / "full-context.json"
        prepared = cli(scripts / "prepare_full_context.py", "--manifest", self.master, "--terminology", self.terms,
                       "--out", snapshot, "--config", config, "--confirmation", receipt)
        self.assertFalse(json.loads(prepared.stdout)["read_or_reviewed"])
        review = suite.review(row)
        ledger = dump(self.root / "ledger.json", [review])
        report_path = self.root / "audit.json"
        def audit(expected=0, report=report_path):
            return cli(scripts / "audit_translation.py", "--manifest", self.master, "--terminology", self.terms,
                       "--ledger", ledger, "--report", report, "--config", config, "--confirmation", receipt, expected=expected)
        audit(expected=1)
        self.assertEqual(suite.tm.read_json(report_path)["full_read_evidence"]["missing"], [row["id"]])
        review.update(full_text_read=True, terminology_read=True,
                      full_read_context={"path": snapshot.name, "sha256": suite.tm.digest(snapshot.read_bytes())})
        dump(ledger, [review]); audit()
        report = suite.tm.read_json(report_path)
        self.assertTrue(report["review_complete"])
        self.assertTrue(report["full_read_required"])
        original = snapshot.read_bytes()
        audit(expected=2, report=snapshot)
        self.assertEqual(snapshot.read_bytes(), original)
        snapshot.write_bytes(original + b"\n"); audit(expected=1)
        self.assertFalse(suite.tm.read_json(report_path)["full_read_evidence"]["ok"])
        snapshot.write_bytes(original)
        changed_terms = suite.term_data(); changed_terms["version"] = "new"
        dump(self.terms, changed_terms); audit(expected=1)
        self.assertIn("terminology is stale", suite.tm.read_json(report_path)["full_read_evidence"]["invalid"][0]["error"])
        dump(self.terms, suite.term_data())
        row["translation_final"] = "Beta!"; dump(self.master, data)
        review["translation_sha256"] = suite.tm.digest(b"Beta!"); dump(ledger, [review])
        audit(expected=1)
        self.assertIn("reviewed candidate", suite.tm.read_json(report_path)["full_read_evidence"]["invalid"][0]["error"])


class LocalModelTests(ExchangeFixture):
    def export(self, **kwargs):
        kwargs.setdefault('handoff_options', {'allow_localized_adaptation': False})
        return super().export(**kwargs)

    # The endpoint is an in-process fixture; no real model service or game is used.
    def server(self, transform=None, declared_extra=0):
        received = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append((self.path, payload, self.headers.get("Authorization")))
                body = json.loads(payload["messages"][1]["content"])
                items = [{"id": row["id"], "translation": "Beta {NAME}" if "{NAME}" in row["original_text"] else "第二句", "uncertainties": []} for row in body["targets"]]
                result = {"model": payload["model"], "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"translations": items})}}]}
                if transform: result = transform(result)
                raw = json.dumps(result).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw) + declared_extra)); self.end_headers(); self.wfile.write(raw)
            def log_message(self, *args): pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/v1", received

    def test_loopback_model_gets_full_text_each_time_and_never_approves_or_writes_mainline(self):
        self.export(); before = self.master.read_bytes()
        base, requests = self.server()
        with patch.dict(os.environ, {"PC98_TEST_LOCAL_KEY": "synthetic-secret"}):
            result = local_model.generate(self.batch, self.batch / "translations.csv", self.root / "model", base=base,
                model="fixture-model", batch_items=1, api_key_env="PC98_TEST_LOCAL_KEY")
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
        self.export(); before = self.master.read_bytes()
        def truncate(value): value["choices"][0]["finish_reason"] = "length"; return value
        base, _ = self.server(truncate)
        with self.assertRaisesRegex(ValueError, "truncated"):
            local_model.generate(self.batch, self.batch / "translations.csv", self.root / "failed", base=base, model="fixture-model")
        self.assertFalse((self.root / "failed/translations.csv").exists())
        self.assertEqual(suite.tm.read_json(self.root / "failed/run.json")["status"], "failed")
        self.assertEqual(self.master.read_bytes(), before)

    def test_incomplete_http_body_is_rejected_even_when_json_parses(self):
        self.export(); before = self.master.read_bytes()
        base, _ = self.server(declared_extra=10)
        with self.assertRaisesRegex(ValueError, "incomplete.*HTTP body"):
            local_model.generate(self.batch, self.batch / "translations.csv", self.root / "short", base=base, model="fixture-model")
        self.assertFalse((self.root / "short/translations.csv").exists())
        self.assertEqual(self.master.read_bytes(), before)

    def test_configured_model_and_release_cli_reuse_choices_without_waiving_review(self):
        self.export(); base, requests = self.server()
        configs = {name: str(dump(self.root / (name + ".json"), {"format": options.CONFIG_FORMAT, "skill": name,
                   "options": {}, "context": {}})) for name in ("translate-pc98-text", "build-pc98-release")}
        project = dump(self.root / "project-options.json", {"format": options.PROJECT_FORMAT, "skills": configs,
            "translation_options": {"translation_backend": "local-openai", "local_api_base": base,
                                    "local_model": "fixture-model", "local_batch_items": 1, "local_json_mode": False,
                                    "allow_localized_adaptation": False}})
        receipt = dump(self.root / "confirmed.json", {"format": options.RECEIPT_FORMAT, "decision": "Synthetic test choice", "skills": options.resolve(project)})
        script = SKILLS / "translate-pc98-text/scripts/local_model.py"
        args = ("--batch", self.batch, "--csv", self.batch / "translations.csv", "--out-dir", self.root / "configured",
                "--config", project, "--confirmation", receipt)
        cli(script, *args, "--backend", "agent", expected=2)
        self.assertEqual(requests, [])
        self.assertFalse((self.root / "configured").exists())
        result = json.loads(cli(script, *args).stdout)
        self.assertFalse(result["reviewed"])
        self.assertEqual(len(requests), 2)
        self.assertTrue(all("response_format" not in payload for _, payload, _ in requests))
        manifest = self.root / "release.json"
        cli(SKILLS / "build-pc98-release/scripts/project_manifest.py", "init", "--manifest", manifest, "--name", "fixture",
            "--config", project, "--confirmation", receipt)
        created = suite.tm.read_json(manifest)
        self.assertEqual(created["project"]["translation_options"]["local_model"], "fixture-model")
        self.assertEqual(created["stages"]["translation_gaps"]["depends_on"], ["review"])
        self.assertEqual(created["stages"]["font"]["depends_on"], ["translation_gaps"])
        self.assertTrue(options.resolve(project)["translate-pc98-text"]["execution_plan"]["translation"]["review_required"])

    def test_context_limit_and_nonlocal_endpoint_fail_before_requests(self):
        self.export(); base, requests = self.server()
        with self.assertRaisesRegex(ValueError, "full text"):
            local_model.generate(self.batch, self.batch / "translations.csv", self.root / "large", base=base, model="fixture-model", max_input_chars=50)
        self.assertEqual(requests, [])
        self.assertFalse((self.root / "large").exists())
        for endpoint in ("https://example.com/v1", "http://127.0.0.1:1234/v1?token=x", "http://name:secret@localhost:1234/v1"):
            with self.assertRaises(ValueError): local_model.endpoint_url(endpoint)

    def test_missing_ids_placeholder_loss_and_refusals_are_rejected(self):
        targets = [{"id": "one", "original_text": "Alpha {NAME}"}, {"id": "two", "original_text": "Beta"}]
        def reply(items):
            return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"translations": items})}}]}
        for items in ([{"id": "one", "translation": "A {NAME}"}],
                      [{"id": "one", "translation": "A"}, {"id": "two", "translation": "B"}],
                      [{"id": "one", "translation": "A {NAME}"}, {"id": "one", "translation": "B"}]):
            with self.assertRaises(ValueError): local_model.decode_reply(reply(items), targets, "fixture-model")
        refused = {"choices": [{"finish_reason": "stop", "message": {"refusal": "cannot complete"}}]}
        with self.assertRaises(ValueError): local_model.decode_reply(refused, targets, "fixture-model")


if __name__ == "__main__":
    unittest.main()
