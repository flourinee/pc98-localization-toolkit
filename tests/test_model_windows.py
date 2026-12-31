# SPDX-License-Identifier: GPL-2.0-only
"""Sliding read views never rewrite either of the existing CSV layouts."""

import csv
import json
import unittest

from helpers import SKILLS, ExchangeFixture, cli_run, dump, gaps, options, skill, tm

windows = skill("translate-pc98-text", "csv_context")


class CsvIndex(unittest.TestCase):
    def test_neighbor_limits_and_complete_semantic_group(self):
        rows = [dict(id=str(i), scene="gate", file="a", original_text=str(i)) for i in range(7)]
        rows[1]["semantic_group"] = rows[2]["semantic_group"] = "a"
        rows[6]["branch_id"] = "other"
        rows[0]["scene"] = "entrance"
        idx = windows.ReadingIndex(rows, [])
        self.assertEqual(idx.select(["3"], "window", 1, 1)[0], ["1", "2", "3", "4"])
        self.assertEqual(idx.select(["3"], "scene", 1, 1)[0], ["1", "2", "3", "4", "5"])
        self.assertEqual(idx.select(["4"], "full", 0, 0)[0], list(map(str, range(7))))
        for keys in (["0", "2"], ["1", "1"], [], ["unknown"]):
            with self.assertRaises(ValueError):
                idx.select(keys, "window", 8, 8)
        for mode, before in (("no", 1), ("window", -1)):
            with self.assertRaises(ValueError):
                idx.select(["1"], mode, before, 2)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            windows.ReadingIndex(rows + [rows[0]], [])
        with self.assertRaisesRegex(ValueError, "semantic group"):
            windows.ReadingIndex(rows, [dict(from_id="1", to_id="2", confirmed=True)])

    def test_explicit_branch_endpoints_are_separate_from_local_neighbors(self):
        rows = [dict(id=str(i), scene="gate", file="a") for i in range(7)]
        edges = [dict(from_id="1", to_id="4", confirmed=True), dict(from_id="1", to_id="6", confirmed=False)]
        idx = windows.ReadingIndex(rows, edges)
        self.assertEqual(idx.select(["1"], "window", 5, 5), (["0", "1"], ["4"], edges))
        self.assertEqual(idx.select(["4"], "window", 5, 5), (["4", "5"], ["1"], edges[:1]))
        for bad in ({}, dict(from_id="0", to_id="unknown", confirmed=True)):
            with self.assertRaises(ValueError):
                windows.ReadingIndex(rows, [bad])
        windows.ReadingIndex(rows, [dict(from_id="unknown", to_id="unknown", confirmed=False)])


class WindowViews(ExchangeFixture):
    def test_gap_and_master_csv_bind_ids_and_leave_source_untouched(self):
        for layout in ("full", "minimal"):
            batch = self.root / ("gap-" + layout)
            gaps.export_batch(self.master, self.terms, batch, csv_layout=layout)
            source = batch / "translations.csv"
            master_view = self.root / f"master-{layout}.csv"
            tm.export_views(self.data, master_view, self.root / f"{layout}.json", layout=layout)
            for path, kwargs in ((source, {"batch": batch}), (master_view, {"manifest": self.master})):
                before = path.read_bytes()
                result = windows.view(path, ["f0:text"], **kwargs)
                self.assertEqual(result["rows"][0]["original_text"], "Alpha {NAME}")
                self.assertTrue(result["binding"])
                self.assertFalse(result["full_read_evidence"])
                self.assertEqual(before, path.read_bytes())
            with self.assertRaisesRegex(ValueError, "gap CSV"):
                windows.view(source, ["f2:text"], batch=batch)

    def test_preserve_existing_csv_columns_and_legacy_file_offset_address(self):
        path = self.root / "source.csv"
        rows = [
            ["file", "offset", "original_text", "voice_notes", "context_before", "context_after", "branch_context"],
            ["A", "0", "One", "A", "preface", "", "edge"],
            ["A", "3", "Two", "", "", "", ""],
            ["B", "0", "Last", "", "", "", ""],
        ]
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(rows)
        view = windows.view(path, ["A:0"], after=1)
        self.assertEqual([x["id"] for x in view["rows"]], ["A:0", "A:3"])
        self.assertEqual(view["rows"][0]["branch_context"], "edge")
        self.assertEqual(view["rows"][0]["voice_notes"], "A")
        self.assertEqual(view["rows"][0]["context_before"], "preface")
        self.assertIsNone(view["binding"])
        config = dump(
            self.root / "cfg.json", dict(format="pc98-skill-options-v1", skill="translate-pc98-text", options={})
        )
        args = [windows.__file__, "--csv", path, "--id", "A:0", "--window-after", "0"]
        self.assertEqual(len(json.loads(cli_run(*args).stdout)["rows"]), 1)
        output = self.root / "selection.json"
        cli_run(*args, "--config", config, "--out", output)
        self.assertEqual(tm.read_json(output)["targets"], ["A:0"])
        cli_run(*args, "--out", path, expected=2)
        for content in ("id,id,original_text\n1,1,T", "id,offset\nx,1", "file,offset,original_text\nA,0"):
            path.write_text(content)
            with self.assertRaises(ValueError):
                windows.view(path, ["x"])
        path.write_text("id,page,original_text\nr1,p1,a\nr2,p2,b")
        self.assertEqual(len(windows.view(path, ["r1"])["rows"]), 1)

    def test_cli_uses_shared_mode_and_handoff_reuses_developer_choice(self):
        paths = {}
        for skill_name in ("translate-pc98-text", "build-pc98-release"):
            profile = dump(
                self.root / (skill_name + ".json"), dict(format=options.CONFIG_FORMAT, skill=skill_name, options={})
            )
            paths[skill_name] = profile.name
        project = dump(
            self.root / "project.json",
            dict(
                format=options.PROJECT_FORMAT,
                skills=paths,
                translation_options={
                    "local_context_mode": "window",
                    "local_window_before": 1,
                    "local_window_after": 0,
                    "translation_backend": "local-openai",
                    "allow_localized_adaptation": True,
                    "require_full_read": True,
                },
            ),
        )
        for entry in options.resolve(project).values():
            self.assertEqual(entry["options"]["local_context_mode"], "window")
        tools = SKILLS / "translate-pc98-text" / "scripts"
        cli_run(
            tools / "translation_gaps.py",
            "export",
            "--manifest",
            self.master,
            "--terminology",
            self.terms,
            "--out-dir",
            self.batch,
            "--config",
            project,
        )
        note = (self.batch / "HANDOFF.md").read_text(encoding="utf8")
        for word in (
            "本批 2 个目标",
            "window",
            "1 和 0",
            "--preflight",
            "full-context.json",
            "基于全文",
            "允许本地化调整",
        ):
            self.assertIn(word, note)
        self.assertNotIn(options.LOCALIZED_ADAPTATION_QUESTION, note)
        args = ["--batch", self.batch, "--csv", self.batch / "translations.csv", "--config", project]
        result = json.loads(cli_run(windows.__file__, *args, "--id", "f0:text").stdout)
        self.assertEqual(result["mode"], "window")
        override = json.loads(
            cli_run(
                tools / "local_model.py",
                *args,
                "--out-dir",
                self.root / "absent",
                "--preflight",
                "--context-mode",
                "scene",
            ).stdout
        )
        self.assertEqual(override["context_mode"], "scene")
        self.assertFalse((self.root / "absent").exists())
        data = tm.read_json(project)
        for key, value in (("local_context_mode", "auto"), ("local_window_after", -1)):
            bad = {**data, "translation_options": dict(data["translation_options"], **{key: value})}
            dump(project, bad)
            with self.assertRaises(options.ToolkitError):
                options.resolve(project)
