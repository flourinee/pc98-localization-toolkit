# SPDX-License-Identifier: GPL-2.0-only
"""Complete source/translation/terminology snapshots for faithful review."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))

from pc98_toolkit import text_manifest

tm = text_manifest
from pc98_toolkit.review_context import CONTEXT_FORMAT
from pc98_toolkit.review_context import audit_full_read as audit_full_read
from pc98_toolkit.review_context import validate_context as validate_context


def source_projection(data):
    return tm.source_projection(data)


def make_context(data, terminology, overrides=(), candidates=None):
    """Build context from an established master and terminology contract."""
    source = source_projection(data)
    rows = tm.effective_records(data, overrides)
    stored = {r["id"]: r for _, r in tm.text_records(data)}
    proposed = candidates or {}
    if set(proposed) - {r["id"] for r in rows} or any(not isinstance(v, str) for v in proposed.values()):
        raise ValueError("review candidates require known IDs and exact text")
    full = []
    for row in rows:
        item = stored[row["id"]]
        full.append(
            {
                "id": row["id"],
                "file": row["file"],
                "original_text": row["original_text"],
                "translation_draft": item["translation_draft"],
                "translation_final": item["translation_final"],
                "translation_second": item.get("translation_second", ""),
                "effective_text": row["effective_text"],
                "reviewed_text": proposed.get(row["id"], row["effective_text"]),
                "candidate_supplied": row["id"] in proposed,
                "speaker": row.get("speaker", ""),
                "scene": row.get("scene", ""),
                "scope": row["scope"],
                "metadata": dict(row.get("metadata", {})),
                "source_fields": {k: v for k, v in item.items() if k not in (*tm.EDITABLE, "raw_hex")},
            }
        )
    result = {
        "format": CONTEXT_FORMAT,
        "source_manifest": source,
        "source_fingerprint": tm.fingerprint(source),
        "full_text": full,
        "terminology": terminology,
        "terminology_fingerprint": tm.fingerprint(terminology),
        "context": dict(data.get("context", {})),
        "controls": [{"file": f["file"], **r} for f in data["files"] for r in f["records"] if r["kind"] == "control"],
    }
    result["snapshot_fingerprint"] = tm.fingerprint(result)
    return result
