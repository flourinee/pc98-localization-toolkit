#!/usr/bin/env python3
"""Prepare complete scene batches with only confirmed branch and consumer context."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.contracts import EffectiveRecord
from pc98_toolkit.io import CLI_ERRORS
from pc98_toolkit.text_manifest import atomic_json, digest, effective_records, load


def prepare(data, overrides=()):
    rows = effective_records(data, overrides)
    by_id = {r["id"]: r for r in rows}
    groups: dict[str, list[EffectiveRecord]] = {}
    for row in rows:
        if row["scope"] == "editable":
            group = row.get("scene") or "file:" + row["file"]
            groups.setdefault(group, []).append(row)
    edges = data.get("context", {}).get("edges", [])
    for edge in edges:
        if edge.get("confirmed") is True and (edge.get("from_id") not in by_id or edge.get("to_id") not in by_id):
            raise ValueError("confirmed branch references missing text")
    batches = []
    for group, members in groups.items():
        ids = {r["id"] for r in members}
        confirmed = [e for e in edges if e.get("confirmed") is True and e.get("from_id") in ids]
        targets = {e["to_id"] for e in confirmed} - ids
        rendered = []
        for row in members:
            rendered.append(
                {
                    **row,
                    "speaker_unresolved": not bool(row.get("speaker")),
                    "source_sha256": digest(row["original_text"].encode("utf-8")),
                    "draft_sha256": digest(row["translation_draft"].encode("utf-8")),
                    "final_sha256": digest(row["translation_final"].encode("utf-8")),
                    "effective_translation_sha256": digest(row["effective_text"].encode("utf-8")),
                    "translation_sha256": digest(row["effective_text"].encode("utf-8")),
                }
            )
        batches.append(
            {
                "scene": group,
                "rows": rendered,
                "confirmed_branches": confirmed,
                "branch_target_context": [by_id[k] for k in sorted(targets)],
                "unconfirmed_branches": [
                    e for e in edges if e.get("from_id") in ids and e.get("confirmed") is not True
                ],
            }
        )
    return {"format": "pc98-context-batches-v1", "adapter_id": data["adapter_id"], "batches": batches}


def main():
    p = ConfiguredParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--overrides", type=Path, action="append", default=[])
    p.add_argument("--out", type=Path, required=True)
    a = configured_args(p, "translate-pc98-text", "prepare_context.py")
    try:
        if a.out.resolve() in {x.resolve() for x in [a.manifest, *a.overrides]}:
            raise ValueError("out must differ from inputs")
        report = prepare(load(a.manifest), a.overrides)
        report["manifest_sha256"] = digest(a.manifest.read_bytes())
        atomic_json(a.out, report)
        print(f"prepared {len(report['batches'])} complete scenes")
        return 0
    except CLI_ERRORS as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
