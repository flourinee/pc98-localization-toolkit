# SPDX-License-Identifier: GPL-2.0-only
"""Complete source/translation/terminology snapshots for faithful review."""

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))

from pc98_toolkit import text_manifest

tm = text_manifest
from terminology import validate_terms

CONTEXT_FORMAT = "pc98-full-review-context-v1"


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


def validate_context(snapshot, data=None, terminology=None):
    if not isinstance(snapshot, dict) or snapshot.get("format") != CONTEXT_FORMAT:
        raise ValueError("expected a complete review-context snapshot")
    if snapshot.get("snapshot_fingerprint") != tm.fingerprint(
        {k: v for k, v in snapshot.items() if k != "snapshot_fingerprint"}
    ):
        raise ValueError("review-context fingerprint differs")
    source = snapshot["source_manifest"]
    if tm.fingerprint(source) != snapshot["source_fingerprint"]:
        raise ValueError("review source fingerprint differs")
    if data is not None and source != source_projection(data):
        raise ValueError("review context belongs to a different source/context revision")
    validate_terms(snapshot["terminology"])
    if tm.fingerprint(snapshot["terminology"]) != snapshot["terminology_fingerprint"]:
        raise ValueError("review terminology fingerprint differs")
    if terminology is not None and snapshot["terminology"] != terminology:
        raise ValueError("review terminology is stale")
    originals = [(f["file"], r) for f in source["files"] for r in f["records"] if r["kind"] == "text"]
    full = snapshot["full_text"]
    if len(full) != len(originals):
        raise ValueError("review context omits text rows")
    for row, (file, original) in zip(full, originals, strict=True):
        if (row.get("id"), row.get("file"), row.get("original_text"), row.get("scope")) != (
            original["id"],
            file,
            original["original_text"],
            original["scope"],
        ):
            raise ValueError("review full-text source identity/order differs")
        if not isinstance(row.get("reviewed_text"), str):
            raise ValueError("review context lacks exact translation text")
    return snapshot


def audit_full_read(data, terminology, records, ledger_path):
    rows = {r["id"]: r for _, r in tm.text_records(data) if r["scope"] == "editable"}
    by_id = {r.get("id"): r for r in records}
    missing, invalid, cache = [], [], {}
    for identifier in rows:
        review = by_id.get(identifier, {})
        reference = review.get("full_read_context")
        if (
            review.get("full_text_read") is not True
            or review.get("terminology_read") is not True
            or not isinstance(reference, dict)
        ):
            missing.append(identifier)
            continue
        try:
            path = Path(reference["path"])
            if not path.is_absolute():
                path = Path(ledger_path).parent / path
            path = path.resolve()
            if path not in cache:
                cached: dict[str, Any] = {"sha256": None}
                try:
                    raw = path.read_bytes()
                    cached["sha256"] = tm.digest(raw)
                    context = validate_context(json.loads(raw.decode("utf-8-sig")), data, terminology)
                    cached["rows"] = {row["id"]: row for row in context["full_text"]}
                except (OSError, ValueError) as error:
                    cached["error"] = str(error)
                cache[path] = cached
            cached = cache[path]
            if "error" in cached:
                raise ValueError(cached["error"])
            if reference.get("sha256") != cached["sha256"]:
                raise ValueError("full-read context file hash differs")
            text = cached["rows"][identifier]["reviewed_text"]
            if tm.digest(text.encode("utf-8")) != review.get("translation_sha256"):
                raise ValueError("reviewed candidate does not match the row review fingerprint")
        except (OSError, ValueError) as error:
            invalid.append({"id": identifier, "error": str(error)})
    return {
        "ok": not missing and not invalid,
        "missing": missing,
        "invalid": invalid,
        "inputs": [{"path": str(path), "sha256": cached["sha256"]} for path, cached in cache.items()],
    }
