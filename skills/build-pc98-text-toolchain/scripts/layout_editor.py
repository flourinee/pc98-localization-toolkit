#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Review PC-98 text, preview window metrics and publish a separate edition."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from layout_project import LayoutProject
from pc98_toolkit.options import ConfiguredParser, configured_args


class Editor:
    PAGE = 200

    def __init__(self, root, project, output, tk, ttk, dialogs):
        self.root, self.project, self.output, self.dialogs = root, project, output, dialogs
        self.current = ""
        self.saved = ""
        self.start = 0
        self.keys: list[str] = []
        self.page: list[str] = []
        root.title("PC-98 · 译文与排版")
        root.geometry("1080x730")
        root.minsize(860, 630)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-s>", self.export)
        root.bind("<Control-Return>", self.approve)

        top = ttk.Frame(root, padding=(18, 12))
        top.pack(fill="x")
        ttk.Label(top, text="译文与排版", font=("TkDefaultFont", 15, "bold")).pack(side="left")
        ttk.Button(top, text="导出审定稿   Ctrl+S", command=self.export).pack(side="right")
        ttk.Label(top, text=str(output)).pack(side="right", padx=16)
        main = ttk.Frame(root, padding=(18, 0, 18, 16))
        main.pack(fill="both", expand=True)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        left = ttk.Frame(main)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        ttk.Label(left, text="搜索编号、角色、原文或译文").pack(anchor="w")
        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=6)
        self.query = ttk.Entry(bar)
        self.query.pack(side="left", expand=True, fill="x")
        self.query.bind("<Return>", self.search)
        ttk.Button(bar, text="搜索", width=6, command=self.search).pack(side="right")
        nav = ttk.Frame(left)
        nav.pack(side="bottom", fill="x", pady=6)
        self.count = ttk.Label(nav)
        self.count.pack(side="left")
        ttk.Button(nav, text="下页", width=5, command=lambda: self.move(1)).pack(side="right")
        ttk.Button(nav, text="上页", width=5, command=lambda: self.move(-1)).pack(side="right")
        scroll = ttk.Scrollbar(left)
        scroll.pack(side="right", fill="y")
        self.rows = tk.Listbox(
            left,
            width=36,
            borderwidth=0,
            highlightthickness=1,
            activestyle="none",
            yscrollcommand=scroll.set,
            exportselection=False,
            selectbackground="#215b72",
            font=("TkDefaultFont", 10),
        )
        self.rows.pack(fill="both", expand=True)
        scroll.configure(command=self.rows.yview)
        self.rows.bind("<<ListboxSelect>>", self.choose)

        detail = ttk.Frame(main)
        detail.grid(row=0, column=1, sticky="nsew")
        self.heading = ttk.Label(detail, font=("TkDefaultFont", 11, "bold"))
        self.heading.pack(anchor="w", pady=(0, 6))
        self.source = tk.Text(
            detail,
            height=6,
            wrap="char",
            borderwidth=0,
            background="#e9eff4",
            width=36,
            padx=10,
            pady=8,
            font=("TkDefaultFont", 11),
        )
        self.source.pack(fill="x")
        ttk.Label(detail, text="终稿  ·  仅确认后的文字会进入导出文件").pack(anchor="w", pady=(12, 5))
        self.edit = tk.Text(
            detail, height=6, width=36, wrap="char", undo=True, padx=10, pady=8, font=("TkDefaultFont", 12)
        )
        self.edit.pack(fill="x")
        self.edit.bind("<<Modified>>", self.modified)
        actions = ttk.Frame(detail)
        actions.pack(fill="x", pady=10)
        ttk.Button(actions, text="确认终稿   Ctrl+Enter", command=self.approve).pack(side="right")
        ttk.Button(actions, text="撤销本条输入", command=self.reset).pack(side="right", padx=8)
        ttk.Label(actions, text="预览样本").pack(side="left")
        self.sample = ttk.Combobox(actions, state="readonly", width=18)
        self.sample.pack(side="left", padx=6)
        self.sample.bind("<<ComboboxSelected>>", self.render)
        self.status = ttk.Label(detail, wraplength=600)
        self.status.pack(side="bottom", fill="x", pady=(8, 0))
        self.canvas = tk.Canvas(detail, background="#101f31", highlightthickness=0, width=300, height=155)
        self.canvas.pack(expand=True, fill="both")
        self.canvas.bind("<Configure>", self.render)
        self.search()

    def text(self):
        return self.edit.get("1.0", "end-1c")

    def abandon(self):
        return self.text() == self.saved or self.dialogs.askyesno("未确认输入", "放弃当前尚未确认的修改？")

    def search(self, event=None):
        if self.abandon():
            self.keys = self.project.search(self.query.get())
            self.start = 0
            self.refresh()

    def move(self, direction):
        start = self.start + direction * self.PAGE
        if 0 <= start < len(self.keys) and self.abandon():
            self.start = start
            self.refresh()

    def refresh(self):
        self.page = self.keys[self.start : self.start + self.PAGE]
        self.rows.delete(0, "end")
        for key in self.page:
            row = self.project.records[key][1]
            short = (row["translation_final"] or row["original_text"]).replace("\n", " ")[:20]
            self.rows.insert("end", f"{key}  {short}")
        self.count.configure(text=f"{self.start + bool(self.page)}–{self.start + len(self.page)} / {len(self.keys)}")
        self.current = next(iter(self.page), "")
        self.rows.selection_set(0)
        self.reset()

    def choose(self, event=None):
        selected = self.rows.curselection()
        if selected and self.abandon():
            self.current = self.page[selected[0]]
            self.reset()
        elif self.current:
            self.rows.selection_clear(0, "end")
            self.rows.selection_set(self.page.index(self.current))

    def reset(self):
        self.canvas.delete("all")
        for box in (self.source, self.edit):
            box.configure(state="normal")
            box.delete("1.0", "end")
        self.sample.set("")
        self.sample.configure(values=())
        self.saved = ""
        writable = False
        if self.current:
            file, row = self.project.records[self.current]
            writable = self.project.writable(self.current)
            state = "可编辑" if writable else "只读"
            self.heading.configure(text=f"{self.current}  ·  {file} + 0x{row['offset']:X}  ·  {state}")
            self.source.insert("1.0", f"原文   {row['original_text']}\n初稿   {row['translation_draft']}")
            self.saved = row["translation_final"]
            self.edit.insert("1.0", self.saved)
        else:
            self.heading.configure(text="没有匹配记录")
            self.status.configure(text="请调整搜索词")
        self.source.configure(state="disabled")
        self.edit.configure(state="normal" if writable else "disabled")
        self.edit.edit_reset()
        self.edit.edit_modified(False)
        self.render()

    def modified(self, event=None):
        if self.edit.edit_modified():
            self.edit.edit_modified(False)
            self.render()

    def render(self, event=None):
        if not self.current:
            return
        self.canvas.delete("all")
        window = self.project.window(self.current)
        text = self.text() or self.project.records[self.current][1]["original_text"]
        try:
            result = self.project.preview(self.current, text)
        except ValueError as error:
            self.status.configure(text=str(error), foreground="#ae3838")
            return
        screens = result["screens"]
        index = max(0, self.sample.current())
        self.sample.configure(
            values=[
                f"{i + 1}  " + "  ".join(f"{k}={v}" for k, v in screen["sample"].items())
                for i, screen in enumerate(screens)
            ]
        )
        self.sample.current(index)
        scale = max(
            0.01,
            min(3, (self.canvas.winfo_width() - 28) / window.width, (self.canvas.winfo_height() - 28) / window.height),
        )
        self.canvas.create_rectangle(
            12, 12, 12 + scale * window.width, 12 + scale * window.height, outline="#4caab0", fill="#152d40"
        )
        for glyph in screens[index]["draws"]:
            x, y = glyph["x"], glyph["y"]
            inside = x + glyph["width"] <= window.width and y + window.line <= window.height
            self.canvas.create_text(
                12 + scale * (x + glyph["width"] / 2),
                12 + scale * (y + window.line / 2),
                text=glyph["char"],
                fill="#edf6fa" if inside else "#ff866e",
                font=("TkFixedFont", -max(1, int(scale * min(window.cell, window.line)))),
            )
        faults = len(result["problems"])
        state = f"超框 {faults} 个字形" if faults else "全部样本在框内"
        self.status.configure(
            text=f"{window.width} × {window.height} px  ·  {len(screens)} 个样本  ·  {state}",
            foreground="#ae3838" if faults else "#17624a",
        )

    def approve(self, event=None):
        if self.current:
            try:
                self.project.approve(self.current, self.text())
            except ValueError as error:
                self.dialogs.showerror("无法确认", str(error))
            else:
                self.saved = self.text()
                i = self.page.index(self.current)
                self.rows.delete(i)
                self.rows.insert(i, f"{self.current}  {self.saved[:20]}")
                self.rows.selection_set(i)
                self.status.configure(text="已确认。导出后写入新目录。", foreground="#17624a")
        return "break"

    def export(self, event=None):
        if self.text() != self.saved:
            self.dialogs.showerror("尚未确认", "请先确认终稿或撤销当前输入。")
            return "break"
        try:
            count = self.project.export(self.output)
        except (ValueError, OSError) as error:
            self.dialogs.showerror("无法导出", str(error))
        else:
            self.dialogs.showinfo("导出完成", f"{count} 条审定译文\n{self.output}")
        return "break"

    def close(self):
        if (self.text() == self.saved and not self.project.dirty) or self.dialogs.askyesno(
            "未导出修改", "放弃未确认或未导出的改动并退出？"
        ):
            self.root.destroy()


def main():
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--csv", type=Path, help="Optional fingerprinted CSV")
    parser.add_argument("--csv-layout", choices=("full", "minimal"), default="full")
    parser.add_argument("--out", type=Path, required=True, help="Separate edition directory")
    parser.add_argument("--export", action="store_true", help="Validate and export without the GUI")
    args = configured_args(parser, "build-pc98-text-toolchain", "layout_editor.py")
    try:
        project = LayoutProject(args.manifest, args.profile, args.csv, csv_layout=args.csv_layout)
        if args.export:
            print(project.export(args.out))
            return
        import tkinter as tk
        from tkinter import messagebox, ttk

        try:
            root = tk.Tk()
        except tk.TclError as error:
            parser.error(str(error))
        Editor(root, project, args.out, tk, ttk, messagebox)
        root.mainloop()
    except (OSError, ValueError, ImportError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
