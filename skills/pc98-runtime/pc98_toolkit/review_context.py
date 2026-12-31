# SPDX-License-Identifier: GPL-2.0-only
"""Bind full-read records to the current source, terminology and reviewed text."""

import json
from pathlib import Path
from typing import Any

from . import text_manifest as tm
from .contracts import TextManifest
from .terminology import validate_terms

CONTEXT_FORMAT = "pc98-full-review-context-v1"


def validate_context(snapshot: Any, data: Any = None, terminology: Any = None) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or snapshot.get("format") != CONTEXT_FORMAT:
        raise ValueError("expected a complete review-context snapshot")
    if snapshot.get("snapshot_fingerprint") != tm.fingerprint(
        {k: v for k, v in snapshot.items() if k != "snapshot_fingerprint"}
    ):
        raise ValueError("review-context fingerprint differs")
    source = snapshot["source_manifest"]
    if tm.fingerprint(source) != snapshot["source_fingerprint"]:
        raise ValueError("review source fingerprint differs")
    if data is not None and source != tm.source_projection(data):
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
    return dict(snapshot)


def audit_full_read(
    data: TextManifest,
    terminology: Any,
    records: list[dict[str, Any]],
    ledger_path: Path,
    *,
    selected_ids: set[str] | None = None,
) -> dict[str, Any]:
    rows = {r["id"]: r for _, r in tm.text_records(data) if r["scope"] == "editable"}
    if selected_ids is not None:
        if not selected_ids.issubset(rows):
            raise ValueError("阅读记录包含范围外的条目")
        rows = {key: row for key, row in rows.items() if key in selected_ids}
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
