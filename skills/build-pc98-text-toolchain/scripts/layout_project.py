# SPDX-License-Identifier: GPL-2.0-only
"""Editing model for fingerprinted v2 views; source inputs remain read-only."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit import layout
from pc98_toolkit import text_manifest as tm
from pc98_toolkit.audit_localization import DEFAULT_PLACEHOLDERS
from pc98_toolkit.contracts import CsvLayout
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.io import json_bytes, protect_inputs, publish_directory, read_json, sha256_file


class LayoutProject:
    def __init__(self, manifest: Path, profile: Path, view: Path | None = None, *, csv_layout: CsvLayout = "full"):
        self.csv_layout = csv_layout
        paths = [manifest, profile]
        if view is not None:
            paths.append(view)
            if csv_layout == "minimal":
                paths.append(tm.minimal_identity_path(view))
        self.inputs = {p.resolve(): sha256_file(p) for p in paths}
        self.profile = read_json(profile)
        inline = layout.inline_pattern(self.profile.get("inline_controls", ()))
        placeholders = self.profile.get("placeholder_regex", DEFAULT_PLACEHOLDERS)
        self.tokens = re.compile(rf"(?:{inline})|(?:{placeholders})|[\x00-\x1f\x7f]")
        self.data = tm.load(manifest)
        if view is not None:
            self.data = tm.import_view(self.data, view, layout=csv_layout)
        self.records = {r["id"]: (e["file"], r) for e, r in tm.text_records(self.data)}
        if not self.records:
            raise ToolkitError("no text records")
        self.windows = {name: layout.Window(**values) for name, values in self.profile["windows"].items()}
        self.default = self.profile["initial"]
        self.assigned = self.profile.get("record_windows", {})
        if (
            self.default not in self.windows
            or not self.assigned.keys() <= self.records.keys()
            or not set(self.assigned.values()) <= self.windows.keys()
        ):
            raise ToolkitError("unknown layout window or record ID")
        layout.audit_screen([], self.profile)
        self.previous: dict[Path, dict[str, str]] = {}
        self.dirty = False

    def search(self, query: str) -> list[str]:
        needle = query.casefold()
        return [
            key
            for key, (file, row) in self.records.items()
            if needle
            in "\n".join(
                [
                    key,
                    file,
                    row.get("speaker", ""),
                    row.get("scene", ""),
                    row["original_text"],
                    row["translation_draft"],
                    row["translation_final"],
                ]
            ).casefold()
        ]

    def writable(self, key: str) -> bool:
        row = self.records[key][1]
        return row["scope"] == "editable" and not row.get("locked", False)

    def window(self, key: str) -> layout.Window:
        return self.windows[self.assigned.get(key, self.default)]

    def preview(self, key: str, text: str) -> dict[str, Any]:
        event = {"record_id": key, "name": "message", "kind": "text", "text": text}
        # The editor has no evidence of surrounding opcodes. Only project traces
        # can establish cross-record cursor state and clearing.
        config = dict(self.profile, initial=self.assigned.get(key, self.default), controls={})
        return layout.audit_screen([event], config)

    def validate(self, key: str, text: str) -> None:
        if not self.writable(key):
            raise ToolkitError(f"{key} · 记录已锁定")
        if not text.strip():
            raise ToolkitError(f"{key} · 终稿不能为空")
        source = self.records[key][1]["original_text"]
        before = [m[0] for m in self.tokens.finditer(source)]
        after = [m[0] for m in self.tokens.finditer(text)]
        if before != after:
            raise ToolkitError(f"{key} · 变量、控制符或顺序已改变")
        if not self.preview(key, text)["ok"]:
            raise ToolkitError(f"{key} · 终稿超出窗口")

    def approve(self, key: str, text: str) -> None:
        self.validate(key, text)
        row = self.records[key][1]
        if row["translation_final"] != text:
            row["translation_final"] = text
            self.dirty = True

    def export(self, directory: Path) -> int:
        output = directory.resolve()
        protect_inputs(output, self.inputs)
        reviewed = {}
        for key, (_, row) in self.records.items():
            text = row["translation_final"]
            if text and self.writable(key):
                self.validate(key, text)
                reviewed[key] = text
        tm.validate(self.data)
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as temp:
            stage = Path(temp) / "edition"
            tm.export_views(self.data, stage / "text.csv", stage / "controls.json", layout=self.csv_layout)
            (stage / "text-manifest.json").write_bytes(json_bytes(self.data))
            (stage / "reviewed.json").write_bytes(json_bytes(reviewed))
            if any(sha256_file(p) != expected for p, expected in self.inputs.items()):
                raise ToolkitError("输入已在外部修改，请重新载入")
            hashes = {p.name: sha256_file(p) for p in stage.iterdir()}
            publish_directory(stage, output, replace=output in self.previous, expected=self.previous.get(output))
            self.previous[output] = hashes
        self.dirty = False
        return len(reviewed)
