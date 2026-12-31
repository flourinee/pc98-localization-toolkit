#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Find missing translations, export a bound CSV, and merge accepted rows into the master."""

from __future__ import annotations

import argparse
import copy
import csv
import json
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import re
import tempfile

import gap_handoff
from pc98_options import ConfiguredParser, configured_args, read_json
from pc98_toolkit.audit_localization import DEFAULT_PLACEHOLDERS
from pc98_toolkit.contracts import TextFile, TextManifest, TextRecord
from pc98_toolkit.io import CLI_ERRORS, atomic_write, publish_directory, sha256_file
from pc98_toolkit.io import json_bytes as json_bytes
from terminology import validate_terms
from translation_context import make_context, source_projection, validate_context
from translation_context import tm as tm

FORMAT = "pc98-translation-gap-batch-v1"
FIXED = (
    "id",
    "file",
    "scene",
    "speaker",
    "reason",
    "original_text",
    "current_draft",
    "current_final",
    "source_fingerprint",
    "baseline_fingerprint",
)
FIELDS = (*FIXED, "translation", "decision", "comment")
KANA = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\uff66-\uff9d]")


def layers(overrides: Sequence[str | Path]) -> list[dict[str, str]]:
    return [{"sha256": sha256_file(p)} for p in overrides]


def scan(data: TextManifest, overrides: Sequence[str | Path] = ()) -> dict[str, Any]:
    effective = {r["id"]: r for r in tm.effective_records(data, overrides)}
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
        "source_fingerprint": tm.fingerprint(source_projection(data)),
        "effective_text_fingerprint": tm.fingerprint(list(effective.values())),
        "missing": missing,
        "suspects": suspects,
        "excluded": excluded,
        "ok": not missing,
    }


def write_csv(path: Path, rows: list[dict[str, Any]], meta: dict[str, Any] | None = None) -> None:
    minimal = meta is not None and meta.get("csv_layout", "full") == "minimal"
    with Path(path).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=tm.MINIMAL_FIELDS if minimal else FIELDS)
        writer.writeheader()
        if minimal:
            writer.writerows({"id": row["id"], "offset": row["_offset"], **row["_phases"]} for row in rows)
        else:
            writer.writerows({key: row[key] for key in FIELDS} for row in rows)
    if minimal and meta is not None:
        decisions = {
            "format": "pc98-gap-decisions-v1",
            "batch_id": meta["batch_id"],
            "decisions": [{"id": row["id"], "decision": row["decision"], "comment": row["comment"]} for row in rows],
        }
        Path(path).with_name("decisions.json").write_bytes(json_bytes(decisions))


def export_batch(
    manifest: Path,
    terminology: Path,
    out_dir: Path,
    *,
    overrides: Sequence[str | Path] = (),
    include_suspects: bool = False,
    target_field: str = "translation_final",
    project_name: str | None = None,
    handoff_notes: Path | None = None,
    handoff_options: dict[str, Any] | None = None,
    csv_layout: str = "full",
) -> dict[str, Any]:
    if target_field not in tm.TRANSLATION_FIELDS:
        raise ValueError("unsupported writeback field")
    if csv_layout not in ("full", "minimal"):
        raise ValueError("CSV layout must be full or minimal")
    raw_manifest = Path(manifest).read_bytes()
    data = tm.validate(json.loads(raw_manifest.decode("utf-8-sig")))
    terms = validate_terms(read_json(terminology))
    handoff, documents = gap_handoff.prepare(
        project_name, handoff_notes, manifest, terminology, overrides, handoff_options, tm.digest
    )
    report = scan(data, overrides)
    by_id = {r["id"]: (f, r) for f, r in tm.text_records(data)}
    selected = [r for r in report["missing"] + (report["suspects"] if include_suspects else []) if not r["blocked"]]
    snapshots, rows = [], []
    for item in selected:
        file, record = by_id[item["id"]]
        view = tm.row_for(file, record)
        fixed = {
            "id": record["id"],
            "file": file["file"],
            "scene": str(record.get("scene", "")),
            "speaker": str(record.get("speaker", "")),
            "reason": item["reason"],
            "original_text": record["original_text"],
            "current_draft": record["translation_draft"],
            "current_final": record["translation_final"],
            "source_fingerprint": view["source_fingerprint"],
            "baseline_fingerprint": view["translation_fingerprint"],
        }
        snapshots.append(
            {"fixed": fixed, "offset": view["offset"], "baseline": {key: record.get(key, "") for key in tm.EDITABLE}}
        )
        rows.append(
            {
                **fixed,
                "translation": record.get(target_field, "") or record["translation_draft"],
                "decision": "pending",
                "comment": "",
                "_offset": view["offset"],
                "_phases": {key: record.get(key, "") for key in tm.TRANSLATION_FIELDS},
            }
        )
    context = make_context(data, terms, overrides)
    context_bytes = json_bytes(context)
    meta = {
        "format": FORMAT,
        "csv_layout": csv_layout,
        "source_fingerprint": tm.fingerprint(source_projection(data)),
        "manifest_sha256_at_export": tm.digest(raw_manifest),
        "target_field": target_field,
        "terminology_fingerprint": tm.fingerprint(terms),
        "override_layers": layers(overrides),
        "full_context_sha256": tm.digest(context_bytes),
        "records": snapshots,
    }
    documents["scan.json"] = json_bytes(report)
    documents["HANDOFF.md"] = gap_handoff.render(handoff, meta, context, report)
    handoff["documents"] = {name: tm.digest(content) for name, content in documents.items()}
    meta["handoff"] = handoff
    meta["batch_id"] = tm.fingerprint(meta)
    out_dir = Path(out_dir).resolve()
    inputs = {
        Path(p).resolve()
        for p in (manifest, terminology, *(overrides or ()), *([handoff_notes] if handoff_notes else ()))
    }
    if out_dir in inputs or any(p.is_relative_to(out_dir) for p in inputs):
        raise ValueError("out_dir must not overwrite input files")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pc98-gaps-", dir=out_dir.parent) as temp:
        staged = Path(temp) / "batch"
        staged.mkdir()
        (staged / "batch.json").write_bytes(json_bytes(meta))
        (staged / "full-context.json").write_bytes(context_bytes)
        for name, content in documents.items():
            (staged / name).write_bytes(content)
        write_csv(staged / "translations.csv", rows, meta)
        publish_directory(staged, out_dir, replace=True)
    return {
        "ok": True,
        "batch_id": meta["batch_id"],
        "exported": len(rows),
        "missing": len(report["missing"]),
        "blocked": [r for r in report["missing"] + report["suspects"] if r["blocked"]],
        "out_dir": str(out_dir),
        "handoff": str(out_dir / "HANDOFF.md"),
        "project_name": project_name,
    }


def load_batch(folder: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    folder = Path(folder)
    meta = read_json(folder / "batch.json")
    if meta.get("format") != FORMAT or meta.get("batch_id") != tm.fingerprint(
        {k: v for k, v in meta.items() if k != "batch_id"}
    ):
        raise ValueError("gap batch identity differs")
    if meta.get("target_field") not in tm.TRANSLATION_FIELDS or meta.get("csv_layout", "full") not in (
        "full",
        "minimal",
    ):
        raise ValueError("unsupported writeback field")
    context_path = folder / "full-context.json"
    raw = context_path.read_bytes()
    if tm.digest(raw) != meta["full_context_sha256"]:
        raise ValueError("full-text context changed after export")
    context = validate_context(json.loads(raw.decode("utf-8-sig")))
    if (
        context["source_fingerprint"] != meta["source_fingerprint"]
        or context["terminology_fingerprint"] != meta["terminology_fingerprint"]
    ):
        raise ValueError("batch and full context disagree")
    ids = [r["fixed"]["id"] for r in meta["records"]]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate batch IDs")
    return meta, context


def read_csv(path: Path, meta: dict[str, Any]) -> list[dict[str, Any]]:
    minimal = meta.get("csv_layout", "full") == "minimal"
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or set(fields) != set(tm.MINIMAL_FIELDS if minimal else FIELDS):
            raise ValueError("gap CSV columns differ or are duplicated")
        rows = list(reader)
    snapshots = {r["fixed"]["id"]: r for r in meta["records"]}
    decisions = {}
    if minimal:
        document = read_json(Path(path).with_name("decisions.json"))
        if document.get("format") != "pc98-gap-decisions-v1" or document.get("batch_id") != meta["batch_id"]:
            raise ValueError("minimal CSV decisions belong to another batch")
        if not isinstance(document.get("decisions"), list):
            raise ValueError("minimal decisions must be a list")
        for decision in document["decisions"]:
            if (
                not isinstance(decision, dict)
                or set(decision) != {"id", "decision", "comment"}
                or not isinstance(decision["comment"], str)
            ):
                raise ValueError("invalid minimal CSV decision")
            if decision["id"] in decisions or decision["id"] not in snapshots:
                raise ValueError("duplicate/unknown decision ID")
            decisions[decision["id"]] = decision
        if set(decisions) != set(snapshots):
            raise ValueError("minimal CSV decision ID set differs")
    seen = set()
    returned = []
    for row in rows:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("truncated gap CSV row")
        identifier = row["id"]
        if identifier in seen or identifier not in snapshots:
            raise ValueError("duplicate or unknown returned ID")
        seen.add(identifier)
        if minimal:
            if row["offset"] != snapshots[identifier]["offset"]:
                raise ValueError("minimal CSV original offset changed")
            row = {
                **snapshots[identifier]["fixed"],
                **decisions[identifier],
                "translation": row[meta["target_field"]],
                "_offset": row["offset"],
                "_phases": {key: row[key] for key in tm.TRANSLATION_FIELDS},
            }
        if any(row[key] != snapshots[identifier]["fixed"][key] for key in FIXED):
            raise ValueError("returned source/context/baseline fields changed: " + identifier)
        if row["decision"] not in ("pending", "accept", "skip"):
            raise ValueError("decision must be pending, accept or skip")
        returned.append(row)
    if seen != set(snapshots):
        raise ValueError("returned ID set differs; retain pending/skip rows rather than dropping them")
    return returned


def guard_text(source: str, translation: object, placeholder_regex: str | None = None) -> None:
    if not isinstance(translation, str) or not translation.strip():
        raise ValueError("accepted translation must be nonblank")
    translation.encode("utf-8")
    pattern = re.compile(placeholder_regex or DEFAULT_PLACEHOLDERS)
    if Counter(m.group(0) for m in pattern.finditer(source)) != Counter(
        m.group(0) for m in pattern.finditer(translation)
    ):
        raise ValueError("placeholder multiset differs")
    if [c for c in source if ord(c) < 32 or ord(c) == 127] != [c for c in translation if ord(c) < 32 or ord(c) == 127]:
        raise ValueError("literal control/newline sequence differs")


def bind_current(
    data: TextManifest, meta: dict[str, Any], overrides: Sequence[str | Path], terminology: dict[str, Any]
) -> dict[str, tuple[TextFile, TextRecord]]:
    if tm.fingerprint(source_projection(data)) != meta["source_fingerprint"]:
        raise ValueError("mainline source/adapter/context identity changed; export a new batch")
    if layers(overrides) != meta["override_layers"]:
        raise ValueError("override set/order/content changed")
    if tm.fingerprint(terminology) != meta["terminology_fingerprint"]:
        raise ValueError("terminology changed; reconcile before importing")
    return {r["id"]: (f, r) for f, r in tm.text_records(data)}


def merge(
    data: TextManifest,
    meta: dict[str, Any],
    rows: list[dict[str, Any]],
    *,
    overrides: Sequence[str | Path] = (),
    terminology: dict[str, Any],
    placeholder_regex: str | None = None,
) -> tuple[TextManifest | None, dict[str, Any]]:
    result = copy.deepcopy(data)
    current = bind_current(result, meta, overrides, terminology)
    effective = {r["id"]: r for r in tm.effective_records(result, overrides)}
    snapshots = {r["fixed"]["id"]: r for r in meta["records"]}
    changed, already, conflicts = [], [], []
    field = meta["target_field"]
    history = result.get("translation_imports", [])
    if not isinstance(history, list):
        raise ValueError("translation_imports must be a list")
    for row in rows:
        if row["decision"] != "accept":
            continue
        identifier = row["id"]
        file, record = current[identifier]
        snapshot = snapshots[identifier]
        view = tm.row_for(file, record)
        try:
            if (
                record["scope"] != "editable"
                or record.get("locked")
                or effective[identifier]["effective_source"] not in ("translation_final", "original_text")
            ):
                raise ValueError("locked, excluded or override-controlled row")
            candidates = row.get("_phases", {field: row["translation"]})
            if set(candidates) - set(tm.TRANSLATION_FIELDS) or any(
                not isinstance(value, str) for value in candidates.values()
            ):
                raise ValueError("invalid translation phase values")
            baseline = {key: snapshot["baseline"].get(key, "") for key in tm.EDITABLE}
            guard_text(record["original_text"], candidates.get(field), placeholder_regex)
            for key, value in candidates.items():
                if key != field and value != baseline[key]:
                    guard_text(record["original_text"], value, placeholder_regex)
            after = {**baseline, **candidates}
            after_fingerprint = tm.fingerprint(after)
            if view["translation_fingerprint"] != tm.fingerprint(baseline):
                legacy_after = tm.fingerprint({key: after[key] for key in snapshot["baseline"]})
                found = any(
                    h.get("batch_id") == meta["batch_id"]
                    and any(
                        item.get("id") == identifier
                        and item.get("after_fingerprint") in (after_fingerprint, legacy_after)
                        for item in h.get("rows", [])
                    )
                    for h in history
                )
                if found and view["translation_fingerprint"] == after_fingerprint:
                    already.append(identifier)
                    continue
                raise ValueError("mainline translation/notes changed since export")
            if all(record.get(key, "") == value for key, value in candidates.items()):
                already.append(identifier)
                continue
            for key, value in candidates.items():
                if key != "translation_second" or value or key in record:
                    cast(dict[str, Any], record)[key] = value
            changed.append(
                {
                    "id": identifier,
                    "before_fingerprint": snapshot["fixed"]["baseline_fingerprint"],
                    "after_fingerprint": after_fingerprint,
                    "translation_sha256": tm.digest(row["translation"].encode("utf-8")),
                    "comment": row["comment"],
                    "phase_sha256": {key: tm.digest(value.encode("utf-8")) for key, value in candidates.items()},
                }
            )
        except ValueError as error:
            conflicts.append({"id": identifier, "error": str(error)})
    if conflicts:
        return None, {"ok": False, "conflicts": conflicts, "applied": False}
    if changed:
        result.setdefault("translation_imports", []).append(
            {
                "batch_id": meta["batch_id"],
                "target_field": field,
                "rows": changed,
                "source_fingerprint": meta["source_fingerprint"],
            }
        )
    return result, {
        "ok": True,
        "changed_ids": [r["id"] for r in changed],
        "already_applied": already,
        "pending": [r["id"] for r in rows if r["decision"] == "pending"],
        "target_field": field,
    }


def import_batch(
    manifest: Path,
    folder: Path,
    csv_path: Path,
    terminology: Path,
    *,
    overrides: Sequence[str | Path] = (),
    placeholder_regex: str | None = None,
    check: bool = False,
) -> dict[str, Any]:
    if (Path(csv_path).parent / "structures.json").exists():
        raise ValueError("plain-text candidate directory requires post-review structure restoration before import")
    manifest = Path(manifest)
    raw = manifest.read_bytes()
    data = tm.validate(json.loads(raw.decode("utf-8-sig")))
    before = tm.digest(raw)
    meta, _ = load_batch(folder)
    rows = read_csv(csv_path, meta)
    result, report = merge(
        data, meta, rows, overrides=overrides, terminology=read_json(terminology), placeholder_regex=placeholder_regex
    )
    if not report["ok"]:
        return report
    report.update(check_only=check, applied=False, before_sha256=before)
    if not check and report["changed_ids"]:
        tm.atomic_json(manifest, result, expected=before, backup=False)
        report.update(applied=True, after_sha256=tm.digest(manifest.read_bytes()))
    return report


def review_context(
    manifest: Path, folder: Path, csv_path: Path, terminology: Path, out: Path, overrides: Sequence[str | Path] = ()
) -> dict[str, Any]:
    if (Path(csv_path).parent / "structures.json").is_file():
        raise ValueError("restore plain candidates before recording a final review context")
    data = tm.load(manifest)
    terms = validate_terms(read_json(terminology))
    meta, _ = load_batch(folder)
    rows = read_csv(csv_path, meta)
    current = bind_current(data, meta, overrides, terms)
    snapshots = {row["fixed"]["id"]: row for row in meta["records"]}
    by_id = {row["id"]: row for row in rows if row["decision"] != "skip"}
    candidates = {}
    for row in by_id.values():
        file, record = current[row["id"]]
        baseline = {key: snapshots[row["id"]]["baseline"].get(key, "") for key in tm.EDITABLE}
        after = {**baseline, **row.get("_phases", {meta["target_field"]: row["translation"]})}
        if tm.row_for(file, record)["translation_fingerprint"] not in (tm.fingerprint(baseline), tm.fingerprint(after)):
            raise ValueError("candidate baseline is stale: " + row["id"])
        if row["translation"].strip():
            candidates[row["id"]] = row["translation"]
    snapshot = make_context(data, terms, overrides, candidates)
    for entry in snapshot["full_text"]:
        candidate = by_id.get(entry["id"])
        if candidate and "_phases" in candidate:
            entry["candidate_phases"] = candidate["_phases"]
    snapshot["snapshot_fingerprint"] = tm.fingerprint(
        {key: value for key, value in snapshot.items() if key != "snapshot_fingerprint"}
    )
    out = Path(out).resolve()
    protected = {Path(p).resolve() for p in (manifest, folder, csv_path, terminology, *(overrides or ()))} | {
        (Path(folder) / name).resolve()
        for name in ("batch.json", "full-context.json", "translations.csv", "decisions.json")
    }
    if out in protected:
        raise ValueError("review context path must be distinct from inputs")
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = json_bytes(snapshot)
    atomic_write(out, payload)
    return {
        "ok": True,
        "full_text_rows": len(snapshot["full_text"]),
        "candidate_rows": len(candidates),
        "sha256": tm.digest(payload),
    }


def main() -> int:
    parser = ConfiguredParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("scan", "export", "import", "review-context"):
        p = sub.add_parser(name)
        p.add_argument("--manifest", type=Path, required=True)
        p.add_argument("--overrides", type=Path, action="append", default=[])
        if name != "scan":
            p.add_argument("--terminology", type=Path, required=True)
        if name == "export":
            p.add_argument("--out-dir", type=Path, required=True)
            p.add_argument("--include-suspects", action=argparse.BooleanOptionalAction, default=False)
            p.add_argument("--target-field", choices=list(tm.TRANSLATION_FIELDS), default="translation_final")
            p.add_argument("--csv-layout", choices=["full", "minimal"], default="full")
            p.add_argument("--project-name", help="Project label for this handoff, not a source-identity override")
            p.add_argument(
                "--handoff-notes", type=Path, help="Optional UTF-8 project instructions copied into this batch"
            )
        if name in ("import", "review-context"):
            p.add_argument("--batch", type=Path, required=True)
            p.add_argument("--csv", type=Path, required=True)
        if name == "import":
            p.add_argument("--check", action="store_true")
            p.add_argument("--placeholder-regex")
        if name == "review-context":
            p.add_argument("--out", type=Path, required=True)
    a = configured_args(parser, "translate-pc98-text", "translation_gaps.py")
    try:
        if a.command == "scan":
            result = scan(tm.load(a.manifest), a.overrides)
        elif a.command == "export":
            result = export_batch(
                a.manifest,
                a.terminology,
                a.out_dir,
                overrides=a.overrides,
                include_suspects=a.include_suspects,
                target_field=a.target_field,
                project_name=a.project_name,
                handoff_notes=a.handoff_notes,
                handoff_options=a.pc98_options,
                csv_layout=a.csv_layout,
            )
        elif a.command == "import":
            result = import_batch(
                a.manifest,
                a.batch,
                a.csv,
                a.terminology,
                overrides=a.overrides,
                placeholder_regex=a.placeholder_regex,
                check=a.check,
            )
        else:
            result = review_context(a.manifest, a.batch, a.csv, a.terminology, a.out, a.overrides)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    except CLI_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
