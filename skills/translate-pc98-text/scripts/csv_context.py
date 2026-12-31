#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read one bounded scene or sliding window from an existing translation CSV."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.io import CLI_ERRORS, atomic_json, protect_inputs, sha256_file
from translation_gaps import load_batch, read_csv, tm

MODES = ("full", "scene", "window")
NOTES = (
    "context_before",
    "context_after",
    "branch_context",
    "voice_notes",
    "technical_notes",
    "branch_id",
    "semantic_group",
    "addressee",
)


def settings(mode, before, after):
    if mode not in MODES or not all(type(v) is int and v >= 0 for v in (before, after)):
        raise ValueError("expected full/scene/window and nonnegative context sizes")


class ReadingIndex:
    """Canonical order comes from the master when available, otherwise CSV order.

    Never interpret file adjacency as a confirmed jump. Split around explicit
    forks, unresolved jumps and cross-file links. Keep their evidence separate.
    """

    def __init__(self, rows, edges):
        self.rows = {r["id"]: r for r in rows}
        if len(self.rows) != len(rows) or not all(self.rows):
            raise ValueError("duplicate or blank context ID")
        self.order = {k: i for i, k in enumerate(self.rows)}
        self.all_edges = edges
        self.edges: dict[str, dict[int, dict[str, Any]]] = {}
        cuts = set()
        for i, edge in enumerate(edges):
            if (
                not isinstance(edge, dict)
                or not isinstance(edge.get("from_id"), str)
                or not isinstance(edge.get("to_id"), str)
            ):
                raise ValueError("invalid branch evidence")
            src, dst = edge["from_id"], edge["to_id"]
            if edge.get("confirmed") is True and (src not in self.rows or dst not in self.rows):
                raise ValueError("confirmed branch references missing text")
            self.edges.setdefault(src, {})[i] = edge
            self.edges.setdefault(dst, {})[i] = edge
            if src in self.rows:
                cuts.add(self.order[src] + 1)
            if dst in self.rows:
                cuts.add(self.order[dst])
        self.position = {}
        self.units: dict[str, tuple[int, bool, str]] = {}
        self.paths: dict[int, list[str]] = {}
        self.members: dict[tuple[int, bool, str], list[str]] = {}
        seen = set()
        last = None
        path = 0
        for i, (identifier, row) in enumerate(self.rows.items()):
            metadata = row.get("metadata", {})
            source = row.get("source_fields", {})
            branch = row.get("branch_id") or metadata.get("branch_id") or source.get("branch_id", "")
            group = row.get("semantic_group") or metadata.get("semantic_group") or source.get("semantic_group", "")
            scene = (row.get("file", ""), row.get("scene", ""), branch)
            if i in cuts or scene != last:
                path = i
                self.paths[path] = []
            last = scene
            siblings = self.paths[path]
            unit = (path, bool(group), group or identifier)
            if group and (scene, group) in seen and self.units[rows[i - 1]["id"]] != unit:
                raise ValueError(f"semantic group crosses a path boundary: {group}")
            seen.add((scene, group))
            self.position[identifier] = (path, len(siblings))
            self.units[identifier] = unit
            self.members.setdefault(unit, []).append(identifier)
            siblings.append(identifier)

    def select(self, targets, mode, before, after):
        settings(mode, before, after)
        if not targets or set(targets) - self.rows.keys() or len(set(targets)) != len(targets):
            raise ValueError("unknown, empty or duplicate context selection")
        if mode == "full":
            return list(self.rows), [], self.all_edges
        paths = {self.position[t][0] for t in targets}
        if len(paths) != 1:
            raise ValueError("select targets on a single scene path")
        siblings = self.paths[paths.pop()]
        selected = set()
        if mode == "scene":
            selected.update(siblings)
        else:
            for target in targets:
                _, pos = self.position[target]
                selected.update(siblings[max(0, pos - before) : pos + after + 1])
        primary = {k for x in selected for k in self.members[self.units[x]]}
        links = {idx: edge for x in primary for idx, edge in self.edges.get(x, {}).items()}
        linked = set()
        evidence = []
        for idx in sorted(links):
            edge = links[idx]
            evidence.append(edge)
            if edge.get("confirmed") is True:
                for key in (edge["from_id"], edge["to_id"]):
                    linked.update(self.members[self.units[key]])
        return (
            sorted(primary, key=self.order.__getitem__),
            sorted(linked - primary, key=self.order.__getitem__),
            evidence,
        )


def view(csv_path, ids, mode="window", before=8, after=8, *, batch=None, manifest=None):
    """Produce a read-only slice. Full and minimal exchanges retain their normal identity checks."""
    csv_path = Path(csv_path)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        raw = list(reader)
    if not columns or len(columns) != len(set(columns)) or any(None in r or None in r.values() for r in raw):
        raise ValueError("invalid CSV columns or row width")
    if batch is not None:
        meta, ctx = load_batch(batch)
        edits = {r["id"]: r for r in read_csv(csv_path, meta)}
        if set(ids) - edits.keys():
            raise ValueError("requested ID is not in the gap CSV")
        rows = [
            {**r, **{k: edits[r["id"]][k] for k in ("translation", "decision", "comment")}} if r["id"] in edits else r
            for r in ctx["full_text"]
        ]
        context = ctx["context"]
        binding = meta["batch_id"]
    elif manifest is not None:
        layout: Literal["minimal", "full"] = "minimal" if set(columns) == set(tm.MINIMAL_FIELDS) else "full"
        data = tm.import_view(tm.load(manifest), csv_path, layout=layout)
        contextual = {r["id"]: {k: r[k] for k in NOTES if k in r} for r in raw}
        rows = [{**r, **contextual[r["id"]]} for r in tm.effective_records(data)]
        context = data.get("context", {})
        binding = tm.fingerprint(tm.source_projection(data))
    else:
        if "original_text" not in columns or "id" not in columns and not {"file", "offset"} <= set(columns):
            raise ValueError("supply --manifest or --batch for identity-bound minimal CSV")
        rows = [
            {
                **r,
                "id": r["id"] if "id" in columns else f"{r['file']}:{r['offset']}",
                "file": r.get("file") or r.get("page", ""),
            }
            for r in raw
        ]
        context = {}
        binding = None
    index = ReadingIndex(rows, context.get("edges", []))
    nearby, linked, edges = index.select(ids, mode, before, after)
    visible = (
        "id",
        "file",
        "scene",
        "speaker",
        "original_text",
        "translation_draft",
        "translation_second",
        "translation_final",
        "translation",
        "translation_first",
        "translation_polished",
        "decision",
        "comment",
        "metadata",
        *NOTES,
    )

    def project(keys):
        return [{k: index.rows[x][k] for k in visible if k in index.rows[x]} for x in keys]

    return {
        "format": "pc98-csv-context-v1",
        "mode": mode,
        "binding": binding,
        "csv_sha256": sha256_file(csv_path),
        "targets": ids,
        "rows": project(nearby),
        "linked_rows": project(linked),
        "edges": edges,
        "full_read_evidence": False,
    }


def main():
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--id", dest="ids", action="append", required=True)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--manifest", type=Path)
    source.add_argument("--batch", type=Path)
    parser.add_argument("--context-mode", choices=MODES, default="window")
    parser.add_argument("--window-before", type=int, default=8)
    parser.add_argument("--window-after", type=int, default=8)
    parser.add_argument("--out", type=Path)
    a = configured_args(parser, "translate-pc98-text", "csv_context.py")
    try:
        result = view(a.csv, a.ids, a.context_mode, a.window_before, a.window_after, batch=a.batch, manifest=a.manifest)
        if a.out:
            protect_inputs(a.out, [x for x in (a.csv, a.batch, a.manifest) if x])
            atomic_json(a.out, result, overwrite=False)
            result = {"out": str(a.out), "rows": len(result["rows"]), "linked_rows": len(result["linked_rows"])}
        print(json.dumps(result, ensure_ascii=False))
    except (KeyError, *CLI_ERRORS) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
