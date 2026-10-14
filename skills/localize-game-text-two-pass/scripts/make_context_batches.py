#!/usr/bin/env python3
"""Add neighboring source context and two-pass localization columns to a CSV."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


REQUIRED = {"file", "offset", "original_text"}
ADDED = (
    "batch_id",
    "context_before",
    "context_after",
    "branch_context",
    "translation_first",
    "translation_polished",
    "accuracy_notes",
    "voice_notes",
    "technical_notes",
    "review_status",
)


def integer(value: str) -> int:
    return int(value.strip(), 0)


def context_line(row: dict[str, str]) -> str:
    speaker = (row.get("speaker") or "").strip()
    prefix = f"{speaker}: " if speaker else ""
    identifier = (row.get("id") or f"{row.get('file')}:{row.get('offset')}").strip()
    return f"[{identifier}] {prefix}{row.get('original_text', '')}"


def group_value(row: dict[str, str], group_field: str) -> str:
    return (row.get(group_field) or row.get("file") or "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--window", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=40)
    parser.add_argument("--group-field", default="scene")
    parser.add_argument("--branch-manifest", type=Path)
    parser.add_argument("--character-bible", type=Path)
    args = parser.parse_args()
    if args.window < 0 or args.batch_size < 1:
        parser.error("--window must be nonnegative and --batch-size must be positive")

    with args.input.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        missing = REQUIRED - set(fieldnames)
        if missing:
            parser.error("input CSV is missing: " + ", ".join(sorted(missing)))
        rows = list(reader)

    branch_edges: dict[str, list[dict[str, str]]] = {}
    if args.branch_manifest:
        data = json.loads(args.branch_manifest.read_text(encoding="utf-8-sig"))
        edges = data.get("edges", data) if isinstance(data, dict) else data
        if not isinstance(edges, list):
            parser.error("branch manifest must be a list or contain edges")
        for edge in edges:
            if not isinstance(edge, dict) or not edge.get("from_id") or not edge.get("to_id"):
                parser.error("each branch edge requires from_id and to_id")
            branch_edges.setdefault(str(edge["from_id"]), []).append(
                {"to_id": str(edge["to_id"]), "condition": str(edge.get("condition", ""))}
            )
    character_bible: dict[str, str] = {}
    if args.character_bible:
        data = json.loads(args.character_bible.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            parser.error("character bible must be a JSON object keyed by speaker")
        character_bible = {str(key): str(value) for key, value in data.items()}

    row_by_id = {
        str(row.get("id") or f"{row.get('file')}:{row.get('offset')}"): row for row in rows
    }
    groups: dict[str, list[tuple[int, dict[str, str]]]] = {}
    group_order: list[str] = []
    for original_index, row in enumerate(rows):
        group = group_value(row, args.group_field)
        if group not in groups:
            groups[group] = []
            group_order.append(group)
        groups[group].append((original_index, row))

    ordered: list[dict[str, str]] = []
    for group in group_order:
        siblings = [
            row
            for _, row in sorted(
                groups[group], key=lambda pair: (integer(pair[1]["offset"]), pair[0])
            )
        ]
        for position, row in enumerate(siblings):
            before = siblings[max(0, position - args.window) : position]
            after = siblings[position + 1 : position + 1 + args.window]
            if not row.get("context_before"):
                row["context_before"] = "\n".join(context_line(item) for item in before)
            if not row.get("context_after"):
                row["context_after"] = "\n".join(context_line(item) for item in after)
            if not row.get("batch_id"):
                row["batch_id"] = f"{group or 'ungrouped'}:{position // args.batch_size + 1:03d}"
            row_id = str(row.get("id") or f"{row.get('file')}:{row.get('offset')}")
            branch_lines = []
            for edge in branch_edges.get(row_id, []):
                target = row_by_id.get(edge["to_id"])
                rendered = context_line(target) if target else f"[{edge['to_id']}] <missing target>"
                prefix = f"if {edge['condition']}: " if edge["condition"] else ""
                branch_lines.append(prefix + rendered)
            if not row.get("branch_context"):
                row["branch_context"] = "\n".join(branch_lines)
            speaker = (row.get("speaker") or "").strip()
            if not row.get("voice_notes") and speaker in character_bible:
                row["voice_notes"] = character_bible[speaker]
            for field in ADDED[4:]:
                row.setdefault(field, "")
            ordered.append(row)

    output_fields = fieldnames + [field for field in ADDED if field not in fieldnames]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(ordered)
    print(f"wrote {len(ordered)} contextual rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
