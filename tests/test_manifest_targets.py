# SPDX-License-Identifier: GPL-2.0-only
"""Exercise actual mapped consumer streams, including an entry inside a text run."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from plan_tools import process
from typing import Any
from test_spec_text import glyphs, make_spec
from test_static_interpreter import rule
from pc98_toolkit.engine_adapter import DemoAdapter
from test_relocation import SPEC, SpecAdapter, digest, load_spec, main
from pc98_toolkit import audit_ops, project_manifest, targets, text_manifest as tm
from pc98_toolkit.io import json_bytes, read_json, sha256_file
from pc98_toolkit.page_graph import read_pages
from pc98_toolkit.static_vm import token_record


class ManifestBuild(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        self.out = root / "out"
        self.plan = root / "plan.json"
        model = make_spec(
            rule(
                "call",
                "21",
                [{"name": "addr", "type": "u16le", "target": {"base": "file"}}],
                flow={"type": "call", "target": "addr"},
            ),
            rule("return", "22", flow={"type": "return"}),
            rule("halt", "00", flow={"type": "halt"}),
            *glyphs(),
        ).data
        (root / "evidence.md").write_bytes((SPEC.parent / "evidence.md").read_bytes())
        (root / "spec.json").write_bytes(json_bytes(model))
        self.sources = {
            "A": "始".encode("cp932") + b"\x21\x04\0\0",
            "disk/B": "東京日本".encode("cp932") + b"\x22",
            "UI": "絵".encode("cp932") + b"\0",
        }
        links = {"A:call:0": "disk/B"}
        _, pages, _ = read_pages(SpecAdapter(load_spec(root / "spec.json")), self.sources, links)
        files = []
        for name, raw in self.sources.items():
            path = root / "src" / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(raw)
            records = [token_record(token) for token in pages[name]]
            for row in records:
                if row["kind"] == "text":
                    row.update(scope="editable", notes="", translation_draft="", translation_final="汉")
            files.append(dict(file=name, size=len(raw), sha256=digest(raw), records=records))
        self.master = dict(format=tm.FORMAT, adapter_id=model["adapter_id"], files=files)
        (root / "text.json").write_bytes(json_bytes(self.master))
        (root / "map.json").write_bytes(json_bytes({"汉": "f040", "简": "f041"}))
        layer = [
            {
                "id": "disk/B:line:0",
                "source_sha256": digest("東京".encode()),
                "expected_translation_sha256": digest("汉".encode()),
                "translation_final": "简汉简",
            }
        ]
        (root / "override.json").write_bytes(json_bytes(layer))
        dos = dict(spec="spec.json", font_map="map.json", links=links, capacities={"A": 6, "disk/B": 9, "UI": 3})
        win = dict(**dos)
        win.update(capacities={"A": 6, "disk/B": 9}, omit_files={"UI": "DOS-only menu"})
        self.config: dict[str, Any] = dict(
            manifest="text.json", source_root="src", overrides=["override.json"], targets={"dos": dos, "win": win}
        )
        self.plan.write_bytes(json_bytes(self.config))

    def test_build_gate_and_readback(self):
        with patch("sys.dont_write_bytecode", False):
            report = targets.build_targets(self.plan, self.out)
        dos = self.out / "dos"
        self.assertEqual((dos / "streams/A").read_bytes(), bytes.fromhex("f04021060000"))
        self.assertEqual((dos / "streams/disk/B").read_bytes(), bytes.fromhex("f041f040f041f04022"))
        self.assertFalse((self.out / "win/streams/UI").exists())
        self.assertTrue(
            audit_ops.validate_project_report(self.out / "win/op-audit.json", tm.load(self.out / "win/text.json"))["ok"]
        )
        self.assertEqual(report, targets.build_targets(self.plan, self.out))
        self.assertFalse(any(self.out.rglob("*.pyc")))
        self.assertTrue(targets.preview_impact(self.plan, self.out)["ok"])
        project = project_manifest.create("linked")
        for key, path in {
            "text_manifest": self.root / "text.json",
            "op_static_report": dos / "op-audit.json",
            **{name: dos / "streams" / name for name in self.sources},
        }.items():
            project["artifacts"][key] = {
                "path": str(path.relative_to(self.root)),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
                "sources": [],
            }
        result = project_manifest.op_gate(project, self.root / "project.json")
        self.assertTrue(result["ok"], result)
        (self.root / "pages").write_bytes(
            json_bytes({"pages": {"disk/B": "out/dos/streams/disk/B"}, "links": {"A:call:0": "disk/B"}})
        )
        args = [
            "run",
            "--spec",
            str(self.root / "spec.json"),
            "--font-map",
            str(self.root / "map.json"),
            "--input",
            str(dos / "streams/A"),
            "--plan",
            str(self.root / "pages"),
            "--output",
            str(self.root / "trace"),
        ]
        self.assertEqual(main(args), 0)
        self.assertEqual(
            [e["text"] for e in read_json(self.root / "trace")["events"] if e["kind"] == "text"], ["汉", "汉"]
        )
        self.assertEqual(read_json(dos / "maps/A.json")["links"][0]["target_id"], "disk/B:line:1")
        (dos / "streams/A").write_bytes(bytes.fromhex("f04021000000"))
        self.assertFalse(project_manifest.op_gate(project, self.root / "project.json")["ok"])
        with self.assertRaises(FileExistsError):
            targets.build_targets(self.plan, self.out, baseline=self.out.parent / "none")

    def test_atomic_failure_and_source_identity(self):
        win = self.config["targets"]["win"]
        win["capacities"]["disk/B"] = 8
        self.plan.write_bytes(json_bytes(self.config))
        self.assertFalse(targets.preview_impact(self.plan, self.out)["ok"])
        with self.assertRaisesRegex(ValueError, "capacity"):
            targets.build_targets(self.plan, self.out)
        self.assertFalse(self.out.exists())
        win["omit_files"] = {}
        self.plan.write_bytes(json_bytes(self.config))
        with self.assertRaisesRegex(ValueError, "coverage"):
            targets.build_targets(self.plan, self.out)
        (self.root / "src/A").write_bytes(bytes(6))
        with self.assertRaisesRegex(ValueError, "original file"):
            targets.build_targets(self.plan, self.out)
        self.assertFalse(self.out.exists())

    def test_unmapped_subset_profile_and_tampering(self):
        self.config["targets"] = {
            "extra": dict(spec="spec.json", capacities={"UI": 3}, omit_files={"A": "other", "disk/B": "other"})
        }
        self.master["files"][-1]["records"][0].update(scope="out_of_scope", scope_reason="untouched")
        (self.root / "text.json").write_bytes(json_bytes(self.master))
        self.plan.write_bytes(json_bytes(self.config))
        targets.build_targets(self.plan, self.out)
        folder = self.out / "extra"
        self.assertTrue(
            audit_ops.validate_project_report(folder / "op-audit.json", tm.load(folder / "text.json"))["ok"]
        )
        self.assertEqual((folder / "streams/UI").read_bytes(), self.sources["UI"])
        profile = folder / "interpreter/linked-profile.json"
        bound = read_json(profile)
        bound["links"] = {"UI:line:0": "UI"}
        profile.write_bytes(json_bytes(bound))
        with self.assertRaisesRegex(ValueError, "page link"):
            audit_ops.audit(folder / "text.json", self.root / "src", folder / "streams", profile)
        with self.assertRaisesRegex(ValueError, "generated"):
            audit_ops._linked_adapters(lambda profile, file_entry: DemoAdapter(), {}, tm.validate(self.master), {}, {})

    def test_unknown_options_and_wrong_master(self):
        self.config["translations"] = "ignored"
        self.plan.write_bytes(json_bytes(self.config))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            targets.build_targets(self.plan, self.out)
        del self.config["translations"]
        self.plan.write_bytes(json_bytes(self.config))
        self.master["files"][0]["records"][0]["name"] = "forged"
        (self.root / "text.json").write_bytes(json_bytes(self.master))
        with self.assertRaisesRegex(ValueError, "OP readback"):
            targets.build_targets(self.plan, self.out)
        self.assertFalse(self.out.exists())

    def test_voice_and_speaker_views_follow_overrides(self):
        plan = dict(
            manifest="text.json", overrides=["override.json"], rules=[dict(when={}, source="東京", allow=["简"])]
        )
        self.plan.write_bytes(json_bytes(plan))
        self.assertTrue(process("roles", self.plan, self.out)["ok"])
        plan["clips"] = "clips.json"
        (self.root / "clips.json").write_bytes(json_bytes([dict(id="voice", scene="", text="简汉简")]))
        self.plan.write_bytes(json_bytes(plan))
        result = process("voices", self.plan, self.root / "candidates")
        self.assertTrue(result["review"][1]["candidates"])

    def test_decode_plan_preserves_external_entry_in_csv_master(self):
        (self.root / "decode-plan").write_bytes(
            json_bytes({"pages": {"disk/B": "src/disk/B", "UI": "src/UI"}, "links": {"A:call:0": "disk/B"}})
        )
        args = [
            "decode",
            "--spec",
            str(self.root / "spec.json"),
            "--input",
            str(self.root / "src/A"),
            "--plan",
            str(self.root / "decode-plan"),
            "--output",
            str(self.root / "decoded"),
        ]
        self.assertEqual(main(args), 0)
        master = tm.create(read_json(self.root / "decoded"), self.root / "src")
        self.assertEqual([row["original_text"] for _, row in tm.text_records(master)], ["始", "東京", "日本", "絵"])
        self.assertEqual(
            [row["id"] for _, row in tm.text_records(master)],
            [row["id"] for _, row in tm.text_records(tm.validate(self.master))],
        )
        with self.assertRaisesRegex(ValueError, "unbound cross-page"):
            SpecAdapter(load_spec(self.root / "spec.json"), "A", external_links={"A:call:0": "disk/B"}).references(
                self.sources["A"]
            )
