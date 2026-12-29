# SPDX-License-Identifier: GPL-2.0-only
"""Compare all returned characters, including follow-up lookups, on fixed maintenance scenarios."""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from helpers import ROOT

from pc98_toolkit.report_logs import view, write_logs
from pc98_toolkit.static_adapter import SpecAdapter
from pc98_toolkit.static_op_spec import load_spec
from pc98_toolkit.static_vm import execute


def display_size(obj):
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def sample(root, expected_events=1):
    fixture = ROOT / "examples/static-interpreter"
    adapter = SpecAdapter(load_spec(fixture / "op-spec.json"))
    blob = (fixture / "SCENE.BIN").read_bytes()
    cases = []
    for i in range(20):
        folder = root / str(i)
        width = 8 + i % 5
        errors = (0, 1, 28, 4)[i // 5]
        problems = [
            {"id": str(k), "kind": "overflow", "file": f"SCENE-{k % width}", "excess": k + 1} for k in range(errors)
        ]
        data = {
            "ok": not problems,
            "routes": [
                execute(adapter, blob, initial_state={"choice": bool(j % 2), "counter": j}) for j in range(width)
            ],
            "problems": problems,
        }
        summary = write_logs(data, folder)
        total = display_size(summary)
        found: list[dict[str, Any]] = []
        cursor = None
        for _ in range((errors + 9) // 10):
            page = view(folder, "issues", limit=10, cursor=cursor)
            cursor = page["next"]
            total += display_size(page)
            found.extend(item["data"] for item in page["items"])
        if i >= 15:
            # Cross-stream triage also requests one relevant event per affected input.
            for k in range(errors):
                details = view(folder, "detail", channel="events", filters={"route": str(k), "kind": "text"})
                total += display_size(details)
                if details["total"] != expected_events:
                    raise AssertionError("missing witness")
        cases.append((display_size(data), total, display_size(summary), found == problems and cursor is None))
    return cases


class LogBudget(unittest.TestCase):
    def test_all_issues_recovered_with_bounded_first_response(self):
        with tempfile.TemporaryDirectory() as directory:
            cases = sample(Path(directory))
        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(AssertionError, "missing witness"):
            sample(Path(d), 2)
        self.assertEqual(len(cases), 20)
        self.assertTrue(all(equal and first <= 2000 for _, _, first, equal in cases))
        self.assertLessEqual(sum(actual for _, actual, _, _ in cases), 0.60 * sum(raw for raw, _, _, _ in cases))
