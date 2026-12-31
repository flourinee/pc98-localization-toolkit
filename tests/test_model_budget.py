# SPDX-License-Identifier: GPL-2.0-only
"""Regression tests for CSV translation batching; no real model required."""

import json
from contextlib import redirect_stderr
from io import StringIO
from typing import Any
from unittest.mock import patch

from helpers import ExchangeFixture, cli_run, dump, edit_csv, gaps
from helpers import local_model as lm

from pc98_toolkit.text_structure import DEFAULT_PLACEHOLDERS, validate_structure


class ModelBudget(ExchangeFixture):
    def setUp(self):
        super().setUp()
        self.export(handoff_options={"allow_localized_adaptation": False})
        self.csv = self.batch / "translations.csv"
        self.out = self.root / "model"
        self.requests: list[dict[str, Any]] = []
        self.enterContext(patch.object(lm, "call_local", side_effect=self.reply))
        self.enterContext(redirect_stderr(StringIO()))

    def reply(self, url, payload, **options):
        msg = json.loads(payload["messages"][1]["content"])
        self.requests.append(msg)
        translations = [{"id": row["id"], "translation": "短句"} for row in msg["targets"]]
        return {
            "model": payload["model"],
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"translations": translations})}}],
        }

    def generate(self, **params):
        return lm.generate(self.batch, self.csv, self.out, model="fixture-model", **params)

    def test_each_snapshot_is_parsed_once_and_repeated_fields_share_plain_prose(self):
        with (
            patch.object(gaps, "validate_context", wraps=gaps.validate_context) as check,
            patch.object(lm, "split_text", wraps=lm.split_text) as split,
        ):
            self.generate()
        self.assertEqual(check.call_count, 1)
        self.assertEqual(split.call_count, 4)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.requests[0]["full_text"], self.requests[1]["full_text"])

    def test_repeated_originals_keep_unique_structure_hashes(self):
        rows = [{"id": k, "original_text": "同文{name}"} for k in ("one", "two")]
        with patch.object(lm, "split_text", wraps=lm.split_text) as split:
            projected, by_id = lm.plain_context({"full_text": rows}, DEFAULT_PLACEHOLDERS, ())
        self.assertEqual(split.call_count, 1)
        for record in projected:
            key = record["id"]
            self.assertEqual(record["original_text"], "同文")
            self.assertEqual(validate_structure(by_id[key])["record_id"], key)
        self.assertIsNot(by_id["one"]["items"], by_id["two"]["items"])
        self.assertNotEqual(by_id["one"]["structure_sha256"], by_id["two"]["structure_sha256"])

    def test_preview_checks_late_overflow_without_network_or_output(self):
        report = self.generate(preflight_only=True, api_key_env="UNSET_MODEL_KEY")["preflight"]
        self.assertEqual(report["batches"], 2)
        self.assertGreater(report["total_input_chars"], report["peak_input_chars"])
        self.assertEqual(report["minimum_remaining_chars"], report["limit"] - report["peak_input_chars"])
        with self.assertRaisesRegex(ValueError, "f1:text"):
            self.generate(max_input_chars=report["peak_input_chars"] - 1)
        self.assertFalse(self.requests)
        self.assertFalse(self.out.exists())
        result = cli_run(lm.__file__, "--batch", self.batch, "--csv", self.csv, "--out-dir", self.out, "--preflight")
        self.assertEqual(json.loads(result.stdout)["preflight"], report)
        self.assertFalse(self.out.exists())
        self.generate(max_input_chars=report["peak_input_chars"])
        self.assertEqual(len(self.requests), 2)

    def test_full_request_preserves_wire_format_and_shares_one_context(self):
        _, context = gaps.load_batch(self.batch)
        rows = gaps.read_csv(self.csv, gaps.load_batch(self.batch)[0])
        projection, _ = lm.plain_context(context, DEFAULT_PLACEHOLDERS, ())
        plans = list(lm.FullRequests(rows, context, projection, "s", {"a": 1}, 1))
        self.assertIs(plans[0].prefix, plans[1].prefix)
        self.assertIs(plans[0].suffix, plans[1].suffix)
        for p in plans:
            controls = [
                {key: r[key] for key in ("file", "id", "offset", "name") if key in r} for r in context["controls"]
            ]
            targets = [{k: r[k] for k in ("id", "original_text", "current_draft")} for r in p.rows]
            expected = {
                "a": 1,
                "full_text": projection,
                "terminology": context["terminology"],
                "context": context["context"],
                "targets": targets,
                "controls": controls,
            }
            actual = p.payload("fixture-model", 0, 42, True)["messages"][1]["content"]
            self.assertEqual(actual, json.dumps(expected, ensure_ascii=False))
            self.assertEqual(p.chars, len(actual) + 1)

    def test_resume_uses_ids_not_positions_and_rechecks_method_and_payload(self):
        self.generate()
        edit_csv(self.csv, lambda rows: rows.reverse())
        self.generate()
        latest = gaps.read_json(self.out / "run.json")
        self.assertEqual([r["slot"] for r in latest["batches"]], [2, 1])
        self.assertTrue(all(b["reused"] for b in latest["batches"]))
        self.assertEqual(len(self.requests), 2)
        (self.out / "request-0001.json").write_bytes(b"corrupt")
        self.generate()
        self.assertEqual(len(self.requests), 3)
        self.generate(temperature=0.5)
        self.assertEqual(len(self.requests), 5)
        self.generate(temperature=0.5, structural_symbols=["@"])
        self.assertEqual(len(self.requests), 7)

    def test_recover_after_failure_preserves_success(self):
        def interrupt(*args, **kwargs):
            if self.requests:
                raise OSError("network error")
            return self.reply(*args, **kwargs)

        with patch.object(lm, "call_local", side_effect=interrupt), self.assertRaises(OSError):
            self.generate()
        self.assertFalse((self.out / "translations.csv").exists())
        self.generate()
        self.assertEqual(len(self.requests), 2)
        saved = gaps.read_json(self.out / "run.json")["batches"]
        self.assertEqual([r["reused"] for r in saved], [True, False])
        self.assertTrue(all(r["remaining_chars"] + r["input_chars"] == 120000 for r in saved))

    def test_legacy_cache_requires_valid_context_and_exact_request(self):
        self.generate()
        run = gaps.read_json(self.out / "run.json")
        del run["cache_version"]
        for batch in run["batches"]:
            del batch["format"]
            del batch["slot"]
        for receipt in self.out.glob("cache-*.json"):
            receipt.unlink()
        dump(self.out / "run.json", run)
        self.generate()
        self.assertEqual(len(self.requests), 2)
        self.assertTrue((self.out / "cache-0001.json").is_file())
        (self.out / "cache-extra.json").write_bytes(b"not a receipt")
        (self.out / "cache-0001.json").write_bytes(b"bad")
        (self.out / "cache-0002.json").write_bytes(b"{}")
        self.generate()
        self.assertEqual(len(self.requests), 4)

    def test_no_contradictory_adaptation_setting(self):
        with self.assertRaisesRegex(ValueError, "localization choice"):
            self.generate(allow_localized_adaptation=True)
        self.export()
        with self.assertRaisesRegex(ValueError, "ask the developer"):
            self.generate()
        self.assertEqual(self.requests, [])
