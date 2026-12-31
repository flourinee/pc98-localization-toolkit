# SPDX-License-Identifier: GPL-2.0-only
"""Negative tests for review provenance, offline replies and complete batch exchanges."""

import json
from copy import deepcopy
from email.message import Message
from http.client import IncompleteRead
from typing import Any
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from helpers import ExchangeFixture, cli, dump, edit_csv, fixture, gaps, skill, term_data, tm
from helpers import local_model as model

from pc98_toolkit.text_structure import DEFAULT_PLACEHOLDERS, split_text

ctx = skill("translate-pc98-text", "translation_context")
restore = skill("translate-pc98-text", "restore_text_structure")


def signed(value, field):
    doc = deepcopy(value)
    doc.pop(field, None)
    doc[field] = tm.fingerprint(doc)
    return doc


class ExchangeFailures(ExchangeFixture):
    def setUp(self):
        super().setUp()
        self.output = self.root / "translated"
        self.csv = self.batch / "translations.csv"

    def test_external_text_and_source_fingerprints(self):
        with self.assertRaises(ValueError):
            ctx.make_context(self.data, term_data(), candidates={"unknown": "foreign"})
        snapshot = ctx.make_context(self.data, term_data())
        invalid: list[dict[str, Any]] = [
            dict(snapshot, source_fingerprint="A"),
            dict(snapshot, terminology_fingerprint="B"),
            dict(snapshot, full_text=[]),
            dict(snapshot, full_text=list(reversed(snapshot["full_text"]))),
        ]
        bad = deepcopy(snapshot)
        bad["full_text"][0]["reviewed_text"] = None
        invalid.append(bad)
        for item in invalid:
            with self.subTest(keys=item.keys()), self.assertRaises(ValueError):
                ctx.validate_context(signed(item, "snapshot_fingerprint"))
        other = fixture(self.root, ["Beta"])
        with self.assertRaises(ValueError):
            ctx.validate_context(snapshot, other)
        with self.assertRaises(ValueError):
            ctx.validate_context(snapshot, self.data, dict(term_data(), version="2"))
        with self.assertRaises(ValueError):
            ctx.validate_context(None)
        path = dump(self.root / "review.json", snapshot)
        records = [
            dict(
                id=row["id"],
                full_text_read=True,
                terminology_read=True,
                translation_sha256=tm.digest(row["reviewed_text"].encode()),
                full_read_context=dict(path=str(path), sha256=tm.digest(path.read_bytes())),
            )
            for row in snapshot["full_text"]
        ]
        report = ctx.audit_full_read(self.data, term_data(), records, self.master)
        self.assertTrue(report["ok"])
        self.assertEqual(len(report["inputs"]), 1)

    def test_batch_identity_and_override_order(self):
        for kw in [{"target_field": "original_text"}, {"csv_layout": "wrong"}]:
            with self.assertRaises(ValueError):
                self.export(**kw)
        with self.assertRaises(ValueError):
            gaps.export_batch(self.master, self.terms, self.root)
        self.export()
        meta, _ = gaps.load_batch(self.batch)
        path = self.batch / "batch.json"
        bad = [
            dict(meta, target_field="invalid"),
            dict(meta, full_context_sha256="0"),
            dict(meta, source_fingerprint="0"),
            dict(meta, records=meta["records"] * 2),
        ]
        dump(path, {})
        with self.assertRaises(ValueError):
            gaps.load_batch(self.batch)
        for candidate in bad:
            dump(path, signed(candidate, "batch_id"))
            with self.assertRaises(ValueError):
                gaps.load_batch(self.batch)
        with self.assertRaisesRegex(ValueError, "override set"):
            gaps.bind_current(self.data, dict(meta, override_layers=["a"]), [], term_data())
        for body in ["id,id\nx,x\n", ",".join(gaps.FIELDS) + "\nshort\n"]:
            self.csv.write_text(body, encoding="utf8")
            with self.assertRaises(ValueError):
                gaps.read_csv(self.csv, meta)
        for _, record in tm.text_records(self.data):
            record["scope"] = "resource_key"
            record["scope_reason"] = "literal"
        self.assertEqual(len(gaps.scan(self.data)["excluded"]), 3)

    def test_minimal_decisions_and_original_offsets(self):
        self.export(csv_layout="minimal")
        meta, _ = gaps.load_batch(self.batch)
        path = self.batch / "decisions.json"
        data = tm.read_json(path)
        for doc in [
            {},
            dict(data, decisions={}),
            dict(data, decisions=[{}]),
            dict(data, decisions=data["decisions"] * 2),
        ]:
            dump(path, doc)
            with self.assertRaises(ValueError):
                gaps.read_csv(self.csv, meta)
        dump(path, data)
        gaps.review_context(self.master, self.batch, self.csv, self.terms, self.report_path())
        row = tm.read_json(self.report_path())["full_text"][0]
        self.assertIn("candidate_phases", row)
        with self.assertRaisesRegex(ValueError, "distinct"):
            gaps.review_context(self.master, self.batch, self.csv, self.terms, self.master)
        edit_csv(self.csv, lambda rows: rows[0].update(offset="99"))
        with self.assertRaisesRegex(ValueError, "offset"):
            gaps.read_csv(self.csv, meta)

    def report_path(self):
        return self.root / "candidate.json"

    def test_conflicts_reject_wrong_phases_and_invalid_history(self):
        self.export()
        meta, _ = gaps.load_batch(self.batch)
        self.accept()
        records = gaps.read_csv(self.csv, meta)
        with self.assertRaisesRegex(ValueError, "list"):
            gaps.merge(dict(self.data, translation_imports={}), meta, records, terminology=term_data())
        bad = [dict(records[0], _phases={"other": "bad"}), *records[1:]]
        self.assertFalse(gaps.merge(self.data, meta, bad, terminology=term_data())[1]["ok"])
        self.accept(index=1, value="Beta")
        edit_csv(self.csv, lambda rows: rows[1].update(decision="ignore"))
        with self.assertRaisesRegex(ValueError, "decision"):
            gaps.read_csv(self.csv, meta)
        locked = deepcopy(self.data)
        row = next(tm.text_records(locked))[1]
        row["locked"] = True
        updated = dict(meta, source_fingerprint=tm.fingerprint(tm.source_projection(locked)))
        self.assertFalse(gaps.merge(locked, updated, records, terminology=term_data())[1]["ok"])

    def test_same_candidates_and_optional_second_translation(self):
        row = next(tm.text_records(self.data))[1]
        row["translation_final"] = "テスト {NAME}"
        dump(self.master, self.data)
        self.export(include_suspects=True)
        meta, _ = gaps.load_batch(self.batch)
        records = gaps.read_csv(self.csv, meta)
        for record in records:
            if record["id"] == row["id"]:
                record["decision"] = "accept"
        result, message = gaps.merge(self.data, meta, records, terminology=term_data())
        self.assertTrue(message["ok"])
        self.assertEqual(message["changed_ids"], [])
        self.assertIsNotNone(result)

    def test_review_context_and_scan_cli(self):
        self.export()
        args = ["--manifest", self.master]
        command = gaps.__file__
        cli(command, "scan", *args, expected=1)
        self.accept()
        inputs = [*args, "--batch", self.batch, "--csv", self.csv, "--terminology", self.terms]
        cli(command, "review-context", *inputs, "--out", self.report_path())
        cli(command, "review-context", *inputs, "--out", self.terms, expected=2)
        cli(command, "import", *inputs, "--check")

    def test_restoration_rejects_stale_and_unknown_records(self):
        self.export()
        meta, _ = gaps.load_batch(self.batch)
        key = "f0:text"
        text = split_text("Alpha {NAME}", record_id=key)
        p = {k: meta[k] for k in ("batch_id", "target_field", "full_context_sha256")}
        p.update(
            format="pc98-plain-translation-structure-v1",
            placeholder_regex=DEFAULT_PLACEHOLDERS,
            structural_symbols=[],
            structures={key: text},
        )
        pack = self.root / "pack.json"
        for invalid in [
            {},
            dict(p, batch_id="other"),
            dict(p, structures={"unknown": text}),
            dict(p, structures={key: dict(text, record_id="wrong")}),
        ]:
            dump(pack, signed(invalid, "fingerprint"))
            with self.assertRaises(ValueError):
                restore.restore_batch(self.batch, self.csv, pack, self.output)
        dump(pack, signed(p, "fingerprint"))
        unknown = dump(self.root / "anchors.json", {"unknown": {}})
        with self.assertRaisesRegex(ValueError, "anchors"):
            restore.restore_batch(self.batch, self.csv, pack, self.output, unknown)
        self.assertEqual(restore.restore_batch(self.batch, self.csv, pack, self.output)["restored"], 0)
        self.accept(value="")
        with self.assertRaises(ValueError):
            restore.restore_batch(self.batch, self.csv, pack, self.output)
        self.accept(value="Hello there")
        args = ["--batch", self.batch, "--reviewed-csv", self.csv, "--structure", pack, "--out-dir", self.output]
        cli(restore.__file__, *args)
        self.assertIn("{NAME}", gaps.read_csv(self.output / "translations.csv", meta)[0]["translation"])
        cli(restore.__file__, *args, "--anchors", unknown, expected=2)

    def test_replies_and_budgets_fail_before_network_or_publication(self):
        row = dict(id="a", translation="中文")
        for choices in [
            {},
            dict(model="other"),
            dict(error="stop"),
            dict(choices=[dict(finish_reason="stop", message={})]),
        ]:
            with self.assertRaises(ValueError):
                model.decode_reply(choices, [], "test")
        for body in [
            {},
            dict(translations=[]),
            dict(translations=[dict(row, extra=1)]),
            dict(translations=[dict(row, uncertainties=[0])]),
            dict(translations=[row, row]),
        ]:
            response = dict(choices=[dict(finish_reason="stop", message=dict(content=json.dumps(body)))])
            with self.assertRaises(ValueError):
                model.decode_reply(response, [dict(id="a", original_text="A")], "test")
        self.export(handoff_options={"allow_localized_adaptation": False})
        cases: list[dict[str, Any]] = [
            dict(model=""),
            dict(temperature=-1),
            dict(retries=6),
            dict(api_key_env="PC98_MISSING_FIXTURE_KEY"),
        ]
        for kw in cases:
            with self.assertRaises(ValueError):
                model.generate(self.batch, self.csv, self.output, **dict({"model": "fixture"}, **kw))
        with self.assertRaisesRegex(ValueError, "overwrite"):
            model.generate(self.batch, self.csv, self.batch, model="fixture")
        self.assertFalse(self.output.exists())

    def test_transport_retries_and_short_error_responses(self):
        with patch.object(model.request, "build_opener") as opener, patch.object(model.time, "sleep") as sleep:

            def failed(reason):
                stream = MagicMock()
                stream.closed = False
                stream.read.side_effect = reason
                return HTTPError("http://127.0.0.1", 503, "failure", Message(), stream)

            def query(attempts):
                return model.call_local("http://127.0.0.1", {}, timeout=1, retries=attempts, max_response_bytes=3)

            connect = opener.return_value.open
            connect.side_effect = [failed(IncompleteRead(b"network", 3)), failed(OSError("incomplete"))]
            with self.assertRaisesRegex(ValueError, "HTTP 503"):
                query(1)
            sleep.assert_called_once_with(1)
            connect.side_effect = None
            response = MagicMock()
            response.read.return_value = b"long"
            connect.return_value.__enter__.return_value = response
            with self.assertRaisesRegex(ValueError, "byte limit"):
                query(0)
            response.length = 0
            response.read.return_value = b"[]"
            with self.assertRaisesRegex(ValueError, "non-object"):
                query(0)
            response.read.return_value = b"{}"
            self.assertEqual(query(0), {})
