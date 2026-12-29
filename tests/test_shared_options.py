# SPDX-License-Identifier: GPL-2.0-only
"""Project-wide shared options must preserve their meaning across skill deployments."""

import sys
import unittest
from copy import deepcopy
from typing import Any
from unittest.mock import patch

from helpers import ROOT

from pc98_toolkit.io import read_json
from pc98_toolkit.options import project_catalog

sys.path.insert(0, str(ROOT / "scripts"))
import validate


class SharedOptions(unittest.TestCase):
    def test_compare_operational_constraints_only(self):
        options = project_catalog()
        shared = {key: validate.shared_option(key, spec) for key, spec in options.items()}
        expected = deepcopy(options)
        expected["translation_backend"]["choices"].reverse()
        expected["local_retries"]["description"] = "Skill-specific wording"
        expected["allocation_policy"] = {"type": "string", "default": "append"}
        validate.check_shared_options(expected, shared)
        for option, field, value in (
            ("local_retries", "default", True),
            ("local_temperature", "type", "integer"),
            ("local_retries", "minimum", -1),
            ("local_max_tokens", "maximum", 100000),
            ("local_model", "path", True),
            ("local_json_mode", "nullable", True),
            ("translation_backend", "choices", ["agent", "custom"]),
        ):
            with self.subTest(key=option, field=field), self.assertRaisesRegex(ValueError, option):
                validate.check_shared_options({option: {**options[option], field: value}}, shared)

    def test_reject_malformed_catalog_entries(self):
        options = {"type": "integer", "default": 1}
        change: dict[str, Any]
        for change in (
            {"type": "invalid"},
            {"nullable": "true"},
            {"path": 1},
            {"minimum": False},
            {"minimum": 2, "maximum": 1},
            {"maximum": float("inf")},
            {"minimum": 2},
            {"choices": []},
            {"choices": [1, 1]},
            {"choices": [1, "1"]},
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "setting"):
                validate.shared_option("setting", options | change)
        spec = {"type": "strings", "default": ["one"], "choices": ["one", "two"]}
        self.assertEqual(len(validate.shared_option("values", spec)), 5)

    def test_validate_reports_project_drift(self):
        for name, message in (("project_options.json", "resolver keys"), ("options.json", "maximum differs")):

            def changed(file, name=name):
                info = read_json(file)
                if file.name == name:
                    if name == "project_options.json":
                        info["unknown"] = {}
                    elif file.parent.parent.name == "translate-pc98-text":
                        info["options"]["local_retries"]["maximum"] += 1
                return info

            with (
                self.subTest(name=name),
                patch.object(validate, "read_json", side_effect=changed),
                patch.object(validate, "source_files", return_value=[]),
            ):
                result = validate.validate(ROOT, check_git=False)
                self.assertFalse(result["ok"])
                self.assertIn(message, str(result["problems"]))
