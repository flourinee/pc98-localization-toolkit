# SPDX-License-Identifier: GPL-2.0-only
"""Classify missing translations and possible intentional retentions."""

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import text_manifest as tm
from .contracts import TextManifest
from .io import sha256_file

KANA = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\uff66-\uff9d]")


def scan(data: TextManifest, overrides: Sequence[str | Path] = ()) -> dict[str, Any]:
    layers = [Path(path).resolve() for path in overrides]
    effective = {r["id"]: r for r in tm.effective_records(data, layers)}
    # A report can be produced from a different working directory than the release check.
    # The order and content of the layers identify them, not the spelling of their paths.
    versions = {str(path): f"override:{i}:{sha256_file(path)}" for i, path in enumerate(layers)}
    for item in effective.values():
        if item["effective_source"] in versions:
            item["effective_source"] = versions[item["effective_source"]]
    missing, suspects, excluded = [], [], []
    for file, record in tm.text_records(data):
        row = effective[record["id"]]
        if row["scope"] != "editable" or not row["original_text"].strip():
            excluded.append({"id": row["id"], "reason": row["scope"]})
            continue
        blocked = (
            "locked"
            if row.get("locked")
            else "active-override"
            if row["effective_source"] not in ("translation_final", "original_text")
            else None
        )
        common = {
            "id": row["id"],
            "file": file["file"],
            "scene": row.get("scene", ""),
            "speaker": row.get("speaker", ""),
            "blocked": blocked,
        }
        if not row["translation_final"].strip():
            missing.append({**common, "reason": "draft-only" if row["translation_draft"].strip() else "missing-final"})
        else:
            reasons = []
            if row["effective_text"] == row["original_text"]:
                reasons.append("same-as-source")
            if KANA.search(row["effective_text"]):
                reasons.append("remaining-kana")
            if reasons:
                suspects.append({**common, "reason": "+".join(reasons)})
    return {
        "format": "pc98-translation-gap-report-v1",
        "source_fingerprint": tm.fingerprint(tm.source_projection(data)),
        "effective_text_fingerprint": tm.fingerprint(list(effective.values())),
        "missing": missing,
        "suspects": suspects,
        "excluded": excluded,
        "ok": not missing,
    }
