# SPDX-License-Identifier: GPL-2.0-only
"""Regression tests for CSV translation batching; no real model required."""
from contextlib import redirect_stderr
from io import StringIO
from typing import Any
import json
from unittest.mock import patch

from helpers import ExchangeFixture, gaps, local_model as lm
from pc98_toolkit.text_structure import validate_structure, DEFAULT_PLACEHOLDERS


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
        return {"model": payload["model"], "choices": [{"finish_reason": "stop",
                "message": {"content": json.dumps({"translations": translations})}}]}

    def generate(self, **params):
        return lm.generate(self.batch, self.csv, self.out, model="fixture-model", **params)

    def test_each_snapshot_is_parsed_once_and_repeated_fields_share_plain_prose(self):
        with patch.object(gaps, "validate_context", wraps=gaps.validate_context) as check, \
             patch.object(lm, "split_text", wraps=lm.split_text) as split:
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
