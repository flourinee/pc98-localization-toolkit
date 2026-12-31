# SPDX-License-Identifier: GPL-2.0-only
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/build-pc98-text-toolchain/scripts"))
import layout_editor
import layout_project

from test_layout_editor import Fixture

from pc98_toolkit import text_manifest as tm
from pc98_toolkit.errors import AdapterError
from pc98_toolkit.io import atomic_json
from pc98_toolkit.layout import Window, advance, audit_screen, reflow


class Profiles(Fixture):
    def test_reflow(self):
        window = Window(48, 32, indent=16)
        controls = ["<w>", "<w>+"]
        profile = dict(initial="w", windows={"w": vars(window)}, inline_controls=controls)
        for br in ("\r", "\n", "\r\n"):
            text = f"<w>甲{br}乙丙<w>+丁"
            wrapped = reflow(text, window, {}, {}, inline_controls=controls)
            self.assertEqual(wrapped, f"<w>甲{br}乙丙<w>+\n丁")
            report = audit_screen([dict(kind="text", name="msg", text=wrapped)], profile)
            self.assertEqual([(p["char"], p["x"], p["y"]) for p in report["problems"]], [("丁", 16, 32)])
        self.assertEqual(reflow("<w>", window, {}, {}, inline_controls=["<w>"]), "<w>")
        self.assertEqual(reflow("甲<w>乙", window, {}, {}), "甲<w>\n乙")
        for bad in ("abc", [""], ["\n"]):
            with self.assertRaises(AdapterError):
                reflow("a", window, {}, {}, inline_controls=bad)

    def test_advances(self):
        w = Window(48, 32, encoding="cp932")
        self.assertEqual([advance(c, w, {}) for c in "ｶ甲"], [8, 16])
        self.assertEqual(advance("☂", w, {"☂": 14}), 14)
        with self.assertRaises(ValueError):
            Window(48, 32, encoding="???")
        with self.assertRaises(AdapterError):
            advance("☂", Window(48, 32, encoding="utf-8"), {})

    def test_minimal_view(self):
        self.cfg["inline_controls"] = ["[K]"]
        atomic_json(self.profile, self.cfg)
        config = self.root / "options.json"
        atomic_json(
            config,
            {
                "format": "pc98-skill-options-v1",
                "skill": "build-pc98-text-toolchain",
                "options": {"text_csv_layout": "minimal"},
                "context": {"layout_profile": self.profile.name},
            },
        )
        with (
            patch.object(
                sys,
                "argv",
                [
                    "editor",
                    "--config",
                    str(config),
                    "--manifest",
                    str(self.manifest),
                    "--out",
                    str(self.out),
                    "--export",
                ],
            ),
            redirect_stdout(io.StringIO()),
        ):
            layout_editor.main()
        view = self.out / "text.csv"
        project = layout_project.LayoutProject(self.manifest, self.profile, view, csv_layout="minimal")
        with self.assertRaisesRegex(ValueError, "控制符"):
            project.approve("b", "[K]B")
        project.approve("b", "更新")
        self.assertEqual(project.export(self.root / "new"), 1)
        tm.minimal_identity_path(view).write_text("{}")
        with self.assertRaisesRegex(ValueError, "外部修改"):
            project.export(self.root / "changed")
