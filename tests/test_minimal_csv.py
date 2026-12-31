# SPDX-License-Identifier: GPL-2.0-only
import copy
import csv
import json
import unittest

import helpers as suite
from helpers import SKILLS, ExchangeFixture, cli, dump, edit_csv, gaps, local_model, options, skill

from pc98_toolkit.errors import ToolkitError

restore_batch = skill("translate-pc98-text", "restore_text_structure").restore_batch


def decide(path, index=0):
    data = json.loads(path.read_text(encoding="utf-8"))
    data["decisions"][index]["decision"] = "accept"
    dump(path, data)


class MinimalCsvTests(ExchangeFixture):
    def test_target_is_required_even_when_historical_draft_has_no_placeholder(self):
        self.data["files"][0]["records"][1]["translation_draft"] = "old draft"
        dump(self.master, self.data)
        self.export(csv_layout="minimal")
        csv_path = self.batch / "translations.csv"
        decide(self.batch / "decisions.json")
        self.assertFalse(gaps.import_batch(self.master, self.batch, csv_path, self.terms)["ok"])
        edit_csv(csv_path, lambda rows: rows[0].update(translation_final="Beta {NAME}"))
        self.assertTrue(gaps.import_batch(self.master, self.batch, csv_path, self.terms)["ok"])

    def test_minimal_view_has_exactly_five_fields_and_roundtrips_all_phases(self):
        path = self.root / "minimal.csv"
        suite.tm.export_views(self.data, path, self.root / "controls.json", "minimal")
        with path.open(encoding="utf-8-sig", newline="") as handle:
            self.assertEqual(csv.DictReader(handle).fieldnames, list(suite.tm.MINIMAL_FIELDS))
        self.assertEqual(suite.tm.import_view(self.data, path, "minimal"), self.data)
        edit_csv(
            path,
            lambda rows: rows[0].update(
                translation_draft="First {NAME}", translation_second="Second {NAME}", translation_final="Final {NAME}"
            ),
        )
        result = suite.tm.import_view(self.data, path, "minimal")
        first = dict(result["files"][0]["records"][1])
        self.assertEqual(
            [first[key] for key in suite.tm.TRANSLATION_FIELDS], ["First {NAME}", "Second {NAME}", "Final {NAME}"]
        )
        self.assertEqual(result["files"][1:], self.data["files"][1:])
        with self.assertRaisesRegex(ValueError, "stale"):
            suite.tm.import_view(result, path, "minimal")

    def test_minimal_identity_sidecar_rejects_missing_ids_offsets_and_source_changes(self):
        path = self.root / "minimal.csv"
        suite.tm.export_views(self.data, path, self.root / "controls.json", "minimal")
        original = path.read_bytes()
        for change in (
            lambda rows: rows.pop(),
            lambda rows: rows.append(dict(rows[0])),
            lambda rows: rows[0].update(offset="0xFFFF"),
        ):
            path.write_bytes(original)
            edit_csv(path, change)
            with self.assertRaises(ToolkitError):
                suite.tm.import_view(self.data, path, "minimal")
        path.write_bytes(original)
        changed = copy.deepcopy(self.data)
        changed["files"][0]["records"][1]["speaker"] = "another speaker"
        with self.assertRaisesRegex(ValueError, "source/adapter/context"):
            suite.tm.import_view(changed, path, "minimal")
        suite.tm.minimal_identity_path(path).unlink()
        with self.assertRaises(OSError):
            suite.tm.import_view(self.data, path, "minimal")

    def test_legacy_master_and_old_full_view_do_not_require_a_second_pass_field(self):
        data = copy.deepcopy(self.data)
        for _, item in suite.tm.text_records(data):
            item.pop("translation_second", None)
        suite.tm.validate(data)
        path = self.root / "old.csv"
        fields = [key for key in suite.tm.FIELDS if key != "translation_second"]
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for file, record in suite.tm.text_records(data):
                row = suite.tm.row_for(file, record)
                row["translation_fingerprint"] = suite.tm.fingerprint(
                    {key: record.get(key) for key in suite.tm.LEGACY_EDITABLE}
                )
                writer.writerow({key: row[key] for key in fields})
        self.assertEqual(suite.tm.import_view(data, path), data)
        next(suite.tm.text_records(data))[1]["translation_second"] = "new second pass"
        with self.assertRaisesRegex(ValueError, "stale"):
            suite.tm.import_view(data, path)

    def test_minimal_gap_import_updates_three_phases_only_for_accepted_rows(self):
        self.export(csv_layout="minimal")
        csv_path = self.batch / "translations.csv"
        with csv_path.open(encoding="utf-8-sig", newline="") as handle:
            self.assertEqual(csv.DictReader(handle).fieldnames, list(suite.tm.MINIMAL_FIELDS))
        edit_csv(
            csv_path,
            lambda rows: rows[0].update(
                translation_draft="First {NAME}", translation_second="Second {NAME}", translation_final="Final {NAME}"
            ),
        )
        before = self.master.read_bytes()
        pending = gaps.import_batch(self.master, self.batch, csv_path, self.terms)
        self.assertFalse(pending["applied"])
        self.assertEqual(self.master.read_bytes(), before)
        decide(self.batch / "decisions.json")
        imported = gaps.import_batch(self.master, self.batch, csv_path, self.terms)
        self.assertTrue(imported["applied"])
        current = suite.tm.load(self.master)
        self.assertEqual(current["files"][0]["records"][1].get("translation_second"), "Second {NAME}")
        self.assertEqual(current["files"][1]["records"][1].get("translation_final"), "")
        self.assertFalse(gaps.import_batch(self.master, self.batch, csv_path, self.terms)["applied"])
        self.assertFalse(self.master.with_name("master.json.bak").exists())

    def test_minimal_gap_decisions_and_control_failures_never_overwrite_mainline(self):
        self.export(csv_layout="minimal")
        csv_path = self.batch / "translations.csv"
        edit_csv(
            csv_path,
            lambda rows: rows[0].update(translation_draft="lost placeholder", translation_final="Final {NAME}"),
        )
        decide(self.batch / "decisions.json")
        before = self.master.read_bytes()
        self.assertFalse(gaps.import_batch(self.master, self.batch, csv_path, self.terms)["ok"])
        self.assertEqual(self.master.read_bytes(), before)
        decisions = options.read_json(self.batch / "decisions.json")
        decisions["decisions"].pop()
        dump(self.batch / "decisions.json", decisions)
        with self.assertRaisesRegex(ValueError, "decision ID set"):
            gaps.import_batch(self.master, self.batch, csv_path, self.terms)
        self.assertEqual(self.master.read_bytes(), before)

    def test_legacy_gap_review_normalizes_baselines_and_rejects_new_phase_conflicts(self):
        for _, record in suite.tm.text_records(self.data):
            record.pop("translation_second", None)
        dump(self.master, self.data)
        self.export()
        meta = options.read_json(self.batch / "batch.json")
        meta.pop("csv_layout")
        for row in meta["records"]:
            row["baseline"].pop("translation_second")
            row.pop("offset")
            row["fixed"]["baseline_fingerprint"] = suite.tm.fingerprint(row["baseline"])
        meta["batch_id"] = suite.tm.fingerprint({key: value for key, value in meta.items() if key != "batch_id"})
        dump(self.batch / "batch.json", meta)
        baselines = {row["fixed"]["id"]: row["fixed"]["baseline_fingerprint"] for row in meta["records"]}
        csv_path = self.batch / "translations.csv"

        def edit(rows):
            for row in rows:
                row["baseline_fingerprint"] = baselines[row["id"]]
            rows[0].update(translation="Final {NAME}", decision="accept")

        edit_csv(csv_path, edit)
        report = gaps.review_context(self.master, self.batch, csv_path, self.terms, self.root / "review.json")
        self.assertGreater(report["candidate_rows"], 0)
        self.assertTrue(gaps.import_batch(self.master, self.batch, csv_path, self.terms)["applied"])
        gaps.review_context(self.master, self.batch, csv_path, self.terms, self.root / "review-after.json")
        data = suite.tm.load(self.master)
        next(suite.tm.text_records(data))[1]["translation_second"] = "New second pass {NAME}"
        dump(self.master, data)
        with self.assertRaisesRegex(ValueError, "baseline is stale"):
            gaps.review_context(self.master, self.batch, csv_path, self.terms, self.root / "stale.json")

    def test_local_model_writes_minimal_candidates_without_accepting_any_phase(self):
        self.export(csv_layout="minimal", target_field="translation_draft")
        base, received = self.server()
        out = self.root / "model"
        local_model.generate(
            self.batch,
            self.batch / "translations.csv",
            out,
            base=base,
            model="fixture-model",
            allow_localized_adaptation=False,
        )
        meta, _ = gaps.load_batch(self.batch)
        rows = gaps.read_csv(out / "translations.csv", meta)
        self.assertTrue(all(row["decision"] == "pending" for row in rows))
        self.assertEqual(rows[0]["_phases"]["translation_draft"], "第二句")
        self.assertEqual(rows[0]["_phases"]["translation_second"], "")
        self.assertEqual(rows[0]["_phases"]["translation_final"], "")
        self.assertNotIn("{NAME}", json.loads(received[0][1]["messages"][1]["content"])["targets"][0]["original_text"])
        restored = self.root / "restored"
        restore_batch(self.batch, out / "translations.csv", out / "structures.json", restored)
        final_rows = gaps.read_csv(restored / "translations.csv", meta)
        self.assertEqual(final_rows[0]["_phases"]["translation_draft"], "第二句{NAME}")
        self.assertTrue(all(row["decision"] == "pending" for row in final_rows))

    def test_configured_minimal_cli_uses_the_shared_layout_option(self):
        config = dump(
            self.root / "config.json",
            {
                "format": options.CONFIG_FORMAT,
                "skill": "build-pc98-text-toolchain",
                "options": {"text_csv_layout": "minimal", "enable_project_vcs": True},
                "context": {},
            },
        )
        tool = SKILLS / "build-pc98-text-toolchain/scripts/text_manifest.py"
        path = self.root / "configured.csv"
        cli(
            tool,
            "export",
            "--manifest",
            self.master,
            "--csv",
            path,
            "--controls",
            self.root / "controls.json",
            "--config",
            config,
        )
        edit_csv(path, lambda rows: rows[0].update(translation_second="Second {NAME}"))
        cli(tool, "import", "--manifest", self.master, "--csv", path, "--out", self.master, "--config", config)
        self.assertEqual(
            suite.tm.load(self.master)["files"][0]["records"][1].get("translation_second"), "Second {NAME}"
        )
        self.assertFalse(self.master.with_name("master.json.bak").exists())
        exported = self.root / "stream.csv"
        cli(
            SKILLS / "build-pc98-text-toolchain/scripts/export_stream_records.py",
            "--input",
            self.master,
            "--text-csv",
            exported,
            "--controls",
            self.root / "stream-controls.json",
            "--manifest",
            self.root / "stream-manifest.json",
            "--source-root",
            self.root,
            "--config",
            config,
        )
        with exported.open(encoding="utf-8-sig", newline="") as handle:
            self.assertEqual(csv.DictReader(handle).fieldnames, list(suite.tm.MINIMAL_FIELDS))


if __name__ == "__main__":
    unittest.main()
