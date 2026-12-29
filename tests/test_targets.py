# SPDX-License-Identifier: GPL-2.0-only
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from test_relocation import DATA, SPEC, digest

from pc98_toolkit.io import atomic_json, read_json
from pc98_toolkit.targets import build_targets


class Targets(unittest.TestCase):
    def test_targets(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            plan = root / "config.json"
            config: dict[str, Any] = dict(
                translations="edits.json",
                targets={
                    k: dict(
                        stream="script",
                        source=str(SPEC.with_name("SCENE.BIN")),
                        spec=str(SPEC),
                        sha256=digest(DATA),
                        capacity=28,
                    )
                    for k in ["DOS", "WIN"]
                },
            )
            atomic_json(root / "edits.json", {"script:message:0": "LONG"})
            config["targets"]["DOS"]["capacity"] = 27
            atomic_json(plan, config)
            out = root / "out"
            with self.assertRaisesRegex(ValueError, "capacity"):
                build_targets(plan, out)
            self.assertFalse(out.exists())
            config["targets"]["DOS"]["capacity"] = 28
            atomic_json(plan, config)
            actual = build_targets(plan, out)
            self.assertEqual(actual, read_json(out / "targets.json"))
            self.assertEqual((out / "DOS/stream.bin").read_bytes(), (out / "WIN/stream.bin").read_bytes())
            self.assertEqual(actual["targets"]["DOS"]["bytes"], 28)
            config["targets"]["WIN"]["records"] = {}
            atomic_json(plan, config)
            with self.assertRaisesRegex(ValueError, "mapping"):
                build_targets(plan, out)

            atomic_json(root / "map.json", {"汉": "f040"})
            config["targets"]["WIN"].update(omit={"script:message:0": "DOS exclusive"}, font_map="map.json")
            atomic_json(plan, config)
            report = build_targets(plan, root / "scoped")
            self.assertIn("font_map", report["targets"]["WIN"]["dependencies"])
            self.assertEqual((root / "scoped/WIN/stream.bin").read_bytes(), DATA)
            config["targets"]["WIN"]["omit"]["script:message:0"] = ""
            atomic_json(plan, config)
            with self.assertRaisesRegex(ValueError, "reason"):
                build_targets(plan, root / "invalid")
