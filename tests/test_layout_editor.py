# SPDX-License-Identifier: GPL-2.0-only
import csv
import io
import json
import runpy
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/build-pc98-text-toolchain/scripts"))
import layout_editor
import layout_project

from pc98_toolkit import text_manifest as tm
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.io import atomic_json, digest, read_json
from pc98_toolkit.static_adapter import SpecAdapter
from pc98_toolkit.static_interpreter import decode
from pc98_toolkit.static_op_spec import load_spec
from pc98_toolkit.targets import build_targets


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.manifest = self.root / "master.json"
        self.out = self.root / "output"
        self.profile = self.root / "view.json"
        self.cfg = dict(
            initial="large",
            windows=dict(large=dict(width=160, height=32), narrow=dict(width=48, height=16)),
            samples={"name": ["甲", "甲乙丙"]},
            record_windows={"b": "narrow"},
        )
        atomic_json(self.profile, self.cfg)
        raw = self.root / "test.bin"
        raw.write_bytes(b"A\x02B!")
        self.data = tm.create(
            dict(
                adapter_id="sample",
                files=[
                    {
                        "file": raw.name,
                        "records": [
                            dict(
                                id="a",
                                kind="text",
                                offset=0,
                                length=1,
                                raw_hex="41",
                                original_text="Hi {name}",
                                speaker="ANA",
                            ),
                            dict(id="ctl", kind="control", offset=1, length=1, raw_hex="02"),
                            dict(
                                id="b",
                                kind="text",
                                offset=2,
                                length=1,
                                raw_hex="42",
                                original_text="B",
                                translation_draft="副本",
                            ),
                            dict(
                                id="locked",
                                kind="text",
                                offset=3,
                                length=1,
                                raw_hex="21",
                                original_text="!",
                                locked=True,
                            ),
                        ],
                    }
                ],
            ),
            self.root,
        )
        atomic_json(self.manifest, self.data)
        self.project = layout_project.LayoutProject(self.manifest, self.profile)


class Project(Fixture):
    def test_edit_full_csv_and_export(self):
        p = self.project
        self.assertEqual(p.search("ana"), ["a"])
        self.assertEqual(p.search("副本"), ["b"])
        self.assertEqual(p.window("b").width, 48)
        self.assertEqual(p.preview("a", "{name}")["samples"], 2)
        self.assertFalse(p.writable("locked"))
        for key, text in (
            ("locked", "阻止"),
            ("a", "   "),
            ("a", "你好"),
            ("b", "abcd\n"),
            ("b", "甲乙丙丁"),
            ("a", "Hi {name}{name}"),
        ):
            with self.assertRaises(ToolkitError):
                p.approve(key, text)
        p.approve("a", "欢迎，{name}")
        self.assertTrue(p.dirty)
        p.approve("a", "欢迎，{name}")
        with self.assertRaisesRegex(ValueError, "overlaps"):
            p.export(self.root)
        self.assertEqual(p.export(self.out), 1)
        self.assertFalse(p.dirty)
        view = self.out / "text.csv"
        data = tm.load(self.out / "text-manifest.json")
        self.assertEqual(tm.import_view(data, view), data)
        with view.open(encoding="utf-8-sig", newline="") as src:
            rows = list(csv.DictReader(src))
        rows[1]["translation_final"] = "更新"
        with view.open("w", encoding="utf-8-sig", newline="") as dest:
            writer = csv.DictWriter(dest, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        updated = layout_project.LayoutProject(self.out / "text-manifest.json", self.profile, view)
        next_dir = self.root / "更新"
        self.assertEqual(updated.export(next_dir), 2)
        self.assertEqual(read_json(next_dir / "reviewed.json"), {"a": "欢迎，{name}", "b": "更新"})
        p.approve("b", "新稿")
        with self.assertRaisesRegex(ValueError, "modified"):
            p.export(self.out)
        self.assertEqual(read_json(self.manifest), self.data)
        self.profile.write_text("{}", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "外部修改"):
            p.export(self.root / "fresh")

    def test_target_consumer(self):
        folder = ROOT / "examples/static-interpreter"
        source, spec = folder / "SCENE.BIN", folder / "op-spec.json"
        raw = source.read_bytes()
        decoded = decode(SpecAdapter(load_spec(spec), "SCENE.BIN"), raw, source.name)
        master = tm.create(decoded, folder)
        atomic_json(self.manifest, master)
        self.cfg["record_windows"] = {}
        atomic_json(self.profile, self.cfg)
        project = layout_project.LayoutProject(self.manifest, self.profile)
        project.approve("SCENE.BIN:message:0", "LONG")
        project.export(self.out)
        plan = dict(
            translations="output/reviewed.json",
            targets={
                "dos": dict(source=str(source), spec=str(spec), stream="SCENE.BIN", sha256=digest(raw), capacity=28)
            },
        )
        atomic_json(self.root / "plan.json", plan)
        self.assertTrue(build_targets(self.root / "plan.json", self.root / "compiled")["ok"])
        self.assertIn(b"LONG", (self.root / "compiled/dos/stream.bin").read_bytes())

    def test_empty_or_invalid_descriptor(self):
        for obj in (
            dict(initial="unknown"),
            dict(record_windows={"absent": "large"}),
            dict(record_windows={"a": "missing"}),
        ):
            self.profile.write_text(json.dumps(self.cfg | obj))
            with self.assertRaisesRegex(ValueError, "unknown"):
                layout_project.LayoutProject(self.manifest, self.profile)
        file = self.data["files"][0]
        file["records"] = []
        file["sha256"] = digest(b"")
        file["size"] = 0
        atomic_json(self.manifest, self.data)
        with self.assertRaisesRegex(ValueError, "no text"):
            layout_project.LayoutProject(self.manifest, self.profile)


class Interface(Fixture):
    def setUp(self):
        super().setUp()
        self.root_window, self.dialogs = MagicMock(), MagicMock()
        self.tk, self.ttk = MagicMock(), MagicMock()
        self.tk.Text.return_value.get.return_value = ""
        self.ttk.Entry.return_value.get.return_value = ""
        self.ttk.Combobox.return_value.current.return_value = -1
        self.tk.Canvas.return_value.winfo_width.return_value = 410
        self.tk.Canvas.return_value.winfo_height.return_value = 210
        self.ui = layout_editor.Editor(self.root_window, self.project, self.out, self.tk, self.ttk, self.dialogs)

    def test_navigation_and_unsaved_protection(self):
        ui = self.ui
        self.assertEqual(ui.current, "a")
        ui.PAGE = 1
        ui.search()
        ui.move(1)
        self.assertEqual(ui.current, "b")
        ui.move(1)
        self.assertEqual(ui.current, "locked")
        ui.edit.configure.assert_called_with(state="disabled")
        ui.move(1)
        ui.move(-1)
        ui.edit.get.return_value = "未确定"
        self.dialogs.askyesno.return_value = False
        ui.move(-1)
        ui.search()
        ui.close()
        self.root_window.destroy.assert_not_called()
        ui.rows.curselection.return_value = (0,)
        ui.choose()
        ui.rows.selection_set.assert_called_with(0)
        self.assertEqual(ui.export(), "break")
        self.assertFalse(self.out.exists())
        self.dialogs.askyesno.return_value = True
        ui.choose()
        ui.edit.get.return_value = ""
        ui.query.get.return_value = "missing"
        ui.search()
        self.assertEqual(ui.current, "")
        ui.rows.curselection.return_value = ()
        ui.choose()
        ui.approve()
        ui.close()
        self.root_window.destroy.assert_called_once()

    def test_render_edit_and_export(self):
        ui = self.ui
        self.assertTrue(ui.canvas.create_text.called)
        ui.edit.get.return_value = "{missing}"
        ui.edit.edit_modified.return_value = True
        ui.modified()
        self.assertIn("unbound", ui.status.configure.call_args.kwargs["text"])
        ui.approve()
        self.assertTrue(self.dialogs.showerror.called)
        ui.edit.edit_modified.return_value = False
        ui.modified()
        ui.edit.get.return_value = "字" * 22 + "{name}"
        ui.sample.current.return_value = 1
        ui.render()
        self.assertIn("超框", ui.status.configure.call_args.kwargs["text"])
        ui.edit.get.return_value = "{name}收信"
        ui.approve()
        self.assertTrue(self.project.dirty)
        ui.close()
        ui.export()
        self.assertEqual(read_json(self.out / "reviewed.json"), {"a": "{name}收信"})
        self.assertTrue(self.dialogs.showinfo.called)
        self.manifest.unlink()
        ui.export()
        self.dialogs.showerror.assert_called()
        self.assertEqual(self.dialogs.showerror.call_args.args[0], "无法导出")

    def test_cli_with_and_without_display(self):
        cli = layout_editor.__file__
        argv = [cli, "--manifest", str(self.manifest), "--profile", str(self.profile), "--out", str(self.out)]
        with patch.object(sys, "argv", argv + ["--export"]), redirect_stdout(io.StringIO()):
            runpy.run_path(cli, run_name="__main__")
        self.assertEqual(read_json(self.out / "reviewed.json"), {})
        self.tk.TclError = RuntimeError
        with (
            patch.object(sys, "argv", argv),
            patch.dict(sys.modules, {"tkinter": self.tk}),
            patch.object(layout_editor, "Editor") as editor,
            redirect_stderr(io.StringIO()),
        ):
            layout_editor.main()
            editor.assert_called_once()
            self.tk.Tk.return_value.mainloop.assert_called_once()
            self.tk.Tk.side_effect = RuntimeError("no display")
            with self.assertRaises(SystemExit):
                layout_editor.main()
            self.manifest.unlink()
            with self.assertRaises(SystemExit):
                layout_editor.main()
