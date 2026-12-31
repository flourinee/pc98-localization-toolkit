# SPDX-License-Identifier: GPL-2.0-only
"""Developer choice survives resolution/handoff without unlocking structural edits."""

import json
from unittest.mock import patch

import helpers as exchange
from helpers import SKILLS, cli, dump, options


class TranslationPolicyTests(exchange.ExchangeFixture):
    def setUp(self):
        super().setUp()
        # Pure text tokens and distinct control records from the synthetic adapter.
        self.data = exchange.fixture(self.root, ("Hello", "Second scene", "Already done"))
        rows = [row for _, row in exchange.tm.text_records(self.data)]
        rows[-1]["translation_final"] = "Complete"
        dump(self.master, self.data)

    def config(self, choice=None, skill="translate-pc98-text", extra=None):
        values = {"allow_localized_adaptation": choice, **(extra or {})}
        return dump(
            self.root / (skill + ".json"),
            {"format": options.CONFIG_FORMAT, "skill": skill, "options": values, "context": {}},
        )

    def test_nullable_choice_resolves_and_inherits_without_guessing(self):
        configs = {
            name: str(self.config(skill=name))
            for name in ("translate-pc98-text", "build-pc98-release", "build-pc98-text-toolchain")
        }
        project = self.root / "project-options.json"
        for choice in (None, False, True):
            with self.subTest(choice=choice):
                dump(
                    project,
                    {
                        "format": options.PROJECT_FORMAT,
                        "skills": configs,
                        "translation_options": {"allow_localized_adaptation": choice},
                    },
                )
                entries = options.resolve(project)
                for entry in entries.values():
                    contract = entry["execution_plan"]["translation_contract"]
                    self.assertIs(contract["allow_localized_adaptation"], choice)
                    self.assertEqual(contract["developer_choice_required"], choice is None)
                    self.assertEqual(contract["text_control_separation"], "required")
                inherited = options.inherit(entries, "translate-pc98-text", "localize-game-text-two-pass")
                self.assertIs(inherited["options"]["allow_localized_adaptation"], choice)
                data = exchange.projects.create("fixture", run_options=entries["build-pc98-release"]["options"])
                self.assertIs(data["project"]["translation_options"]["allow_localized_adaptation"], choice)
        bad: object
        for bad in ("false", 0, [], {}):
            with self.subTest(bad=bad), self.assertRaises(options.ToolkitError):
                options.resolve(self.config(bad))

    def test_pending_choice_allows_preparation_but_no_translation_request(self):
        self.export()
        meta, _ = exchange.gaps.load_batch(self.batch)
        self.assertTrue(meta["handoff"]["translation_contract"]["developer_choice_required"])
        self.assertIsNone(meta["handoff"]["translation_contract"]["allow_localized_adaptation"])
        config = self.config(None, extra={"translation_backend": "local-openai", "local_model": "fixture-model"})
        out = self.root / "model"
        tool = SKILLS / "translate-pc98-text/scripts/local_model.py"
        args = ("--batch", self.batch, "--csv", self.batch / "translations.csv", "--out-dir", out, "--config", config)
        preview = json.loads(cli(tool, *args, "--show-options").stdout)
        self.assertFalse(preview["execution"])
        self.assertTrue(preview["effective"]["execution_plan"]["translation_contract"]["developer_choice_required"])
        cli(tool, *args, expected=2)
        with patch.object(exchange.local_model, "call_local") as call:
            with self.assertRaisesRegex(ValueError, "ask the developer"):
                exchange.local_model.generate(self.batch, self.batch / "translations.csv", out, model="fixture-model")
            call.assert_not_called()
        self.assertFalse(out.exists())

    def test_selected_choice_is_in_model_payload_and_run_record(self):
        base, received = self.server()
        original = self.master.read_bytes()
        for index, (saved, explicit, expected) in enumerate(
            ((False, None, False), (True, None, True), (None, True, True))
        ):
            with self.subTest(saved=saved, explicit=explicit):
                batch = self.root / f"batch-{index}"
                exchange.gaps.export_batch(
                    self.master, self.terms, batch, handoff_options={"allow_localized_adaptation": saved}
                )
                before = len(received)
                output = self.root / f"model-{index}"
                exchange.local_model.generate(
                    batch,
                    batch / "translations.csv",
                    output,
                    base=base,
                    model="fixture-model",
                    allow_localized_adaptation=explicit,
                )
                for _, payload, _ in received[before:]:
                    body = json.loads(payload["messages"][1]["content"])
                    self.assertIs(body["translation_contract"]["allow_localized_adaptation"], expected)
                    self.assertTrue(body["controls"])
                    self.assertTrue(
                        all(target["original_text"] in ("Hello", "Second scene") for target in body["targets"])
                    )
                self.assertIs(
                    options.read_json(output / "run.json")["translation_contract"]["allow_localized_adaptation"],
                    expected,
                )
        self.assertEqual(self.master.read_bytes(), original)

    def test_changed_choice_requires_new_batch(self):
        self.export(handoff_options={"allow_localized_adaptation": False})
        output = self.root / "conflicting"
        with patch.object(exchange.local_model, "call_local") as call:
            with self.assertRaisesRegex(ValueError, "choice differs from the batch"):
                exchange.local_model.generate(
                    self.batch,
                    self.batch / "translations.csv",
                    output,
                    model="fixture-model",
                    allow_localized_adaptation=True,
                )
            call.assert_not_called()
        self.assertFalse(output.exists())

    def test_permission_does_not_bypass_fixed_csv_or_control_guards(self):
        self.export(handoff_options={"allow_localized_adaptation": True})
        original = self.master.read_bytes()
        csv_path = self.batch / "translations.csv"
        exchange.edit_csv(csv_path, lambda rows: rows[0].update(translation="Hello\nextra", decision="accept"))
        rejected = exchange.gaps.import_batch(self.master, self.batch, csv_path, self.terms)
        self.assertFalse(rejected["applied"])
        self.assertIn("control/newline", rejected["conflicts"][0]["error"])
        exchange.edit_csv(csv_path, lambda rows: rows[0].update(id="reordered-unit", translation="Hello"))
        with self.assertRaises(ValueError):
            exchange.gaps.import_batch(self.master, self.batch, csv_path, self.terms)
        self.assertEqual(self.master.read_bytes(), original)
