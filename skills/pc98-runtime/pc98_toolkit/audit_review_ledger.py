#!/usr/bin/env python3
"""Check current review fingerprints and coverage without editing game text."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

SCOPES = {"editable", "structural", "resource_key", "empty", "out_of_scope"}
COVERAGE = {"full", "limited", "mechanical", "unreviewed"}
FINDINGS = {"pass", "needs_work", "pending"}
SHA256 = re.compile(r"[0-9a-fA-F]{64}\Z")


def independent(record: dict[str, Any]) -> bool:
    left, right = record.get("translation_agent"), record.get("review_agent")
    if not isinstance(left, str) or not isinstance(right, str) or not left.strip() or not right.strip():
        return False
    return left.strip().casefold() != right.strip().casefold()


def text_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def string_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value)


def load_ledger(path: Path, snapshot: bytes | None = None) -> list[dict[str, Any]]:
    text = (path.read_bytes() if snapshot is None else snapshot).decode("utf-8-sig")
    records: Any
    if path.suffix.lower() == ".jsonl":
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        data = json.loads(text)
        records = data.get("reviews") if isinstance(data, dict) else data
    if not isinstance(records, list) or not all(isinstance(x, dict) for x in records):
        raise ValueError("ledger must be an array of objects, an object with reviews, or JSONL")
    return records


def validate_review(record: dict[str, Any], *, require_two_pass: bool = False) -> list[str]:
    errors = []
    for field in ("source_sha256", "translation_sha256"):
        value = record.get(field)
        if not isinstance(value, str) or not SHA256.fullmatch(value):
            errors.append(f"invalid_{field}")
    if not isinstance(record.get("coverage"), str) or record["coverage"] not in COVERAGE:
        errors.append("invalid_coverage")
    for field in ("first_pass_reviewed", "second_pass_reviewed"):
        if field in record and type(record[field]) is not bool:
            errors.append(f"invalid_{field}")
    for field in ("accuracy", "terminology", "voice"):
        value = record.get(field)
        allowed = FINDINGS | ({"not_applicable"} if field != "accuracy" else set())
        if not isinstance(value, str) or value not in allowed:
            errors.append(f"invalid_{field}")
        if value == "not_applicable":
            note = record.get(f"{field}_note")
            if not isinstance(note, str) or not note.strip():
                errors.append(f"missing_{field}_note")
    for field in ("context_refs", "pending_actions"):
        if not string_list(record.get(field)):
            errors.append(f"invalid_{field}")
    if record.get("coverage") == "full":
        if require_two_pass and (
            record.get("first_pass_reviewed") is not True or record.get("second_pass_reviewed") is not True
        ):
            errors.append("required_two_passes_incomplete")
        if not record.get("context_refs"):
            errors.append("full_coverage_without_context")
    return errors


def _index_corpus_rows(
    rows: list[dict[str, str]],
    id_field: str,
    source_field: str,
    translation_field: str,
    scope_field: str,
    problems: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    if not rows:
        problems.append({"kind": "empty_corpus"})
    current: dict[str, dict[str, str]] = {}
    scopes: dict[str, str] = {}
    for number, row in enumerate(rows, 1):
        row_id = row.get(id_field)
        if not isinstance(row_id, str) or not row_id.strip():
            problems.append({"row": number, "kind": "missing_id"})
            continue
        if row_id in current:
            problems.append({"id": row_id, "kind": "duplicate_current_id"})
            continue
        if any(not isinstance(row.get(field), str) for field in (source_field, translation_field)):
            problems.append({"id": row_id, "kind": "invalid_text_fields"})
            continue
        scope = row.get(scope_field, "editable")
        if not isinstance(scope, str) or scope not in SCOPES:
            problems.append({"id": row_id, "kind": "invalid_scope"})
            continue
        if scope != "editable" and not (row.get("scope_reason") or "").strip():
            problems.append({"id": row_id, "kind": "missing_scope_reason"})
        if scope == "empty" and row[source_field] != "":
            problems.append({"id": row_id, "kind": "nonempty_source_excluded_as_empty"})
        current[row_id] = row
        scopes[row_id] = scope
    return current, scopes


def _evaluate_row_review(
    row_id: str,
    row: dict[str, str],
    scope: str,
    record: dict[str, Any] | None,
    invalid: set[str],
    source_field: str,
    translation_field: str,
    problems: list[dict[str, Any]],
) -> tuple[dict[str, Any], bool, bool]:
    state: dict[str, Any] = {"id": row_id, "scope": scope}
    if row_id in invalid:
        state["status"] = "invalid_review"
        return state, False, False
    if record is None:
        state["status"] = "missing_review" if scope == "editable" else "excluded"
        return state, False, False
    stale = [
        key
        for key, field in (("source_sha256", source_field), ("translation_sha256", translation_field))
        if record[key].lower() != text_hash(row[field])
    ]
    if stale:
        problems.append({"id": row_id, "kind": "stale_review", "fields": stale})
        state["status"] = "stale_review"
        return state, False, False
    if scope != "editable":
        state["status"] = "excluded"
        return state, False, False
    state["coverage"] = record["coverage"]
    full_reviewed = record["coverage"] == "full"
    findings = [record[field] for field in ("accuracy", "terminology", "voice")]
    if not full_reviewed:
        state["status"] = "incomplete_review"
    elif "needs_work" in findings:
        state["status"] = "needs_work"
    elif "pending" in findings or record["pending_actions"]:
        state["status"] = "pending"
    elif row[source_field] and not row[translation_field]:
        state["status"] = "missing_translation"
    else:
        state["status"] = "ready"
        return state, full_reviewed, True
    return state, full_reviewed, False


def audit(
    rows: list[dict[str, str]],
    reviews: list[dict[str, Any]],
    *,
    id_field: str = "id",
    source_field: str = "original_text",
    translation_field: str = "translation_final",
    scope_field: str = "scope",
    require_two_pass: bool = False,
) -> dict[str, Any]:
    problems: list[dict[str, Any]] = []
    current, scopes = _index_corpus_rows(rows, id_field, source_field, translation_field, scope_field, problems)
    by_id: dict[str, dict[str, Any]] = {}
    invalid: set[str] = set()
    for supplied in reviews:
        row_id = supplied.get("id")
        if not isinstance(row_id, str) or not row_id.strip():
            problems.append({"kind": "missing_review_id"})
            continue
        if row_id in by_id:
            problems.append({"id": row_id, "kind": "duplicate_review_id"})
            invalid.add(row_id)
            continue
        by_id[row_id] = supplied
        errors = validate_review(supplied, require_two_pass=require_two_pass)
        if row_id not in current:
            errors.append("unknown_review_id")
        if errors:
            invalid.add(row_id)
            problems.extend({"id": row_id, "kind": error} for error in errors)

    states = []
    reviewed = 0
    ready = 0
    for row_id, row in current.items():
        state, is_reviewed, is_ready = _evaluate_row_review(
            row_id, row, scopes[row_id], by_id.get(row_id), invalid, source_field, translation_field, problems
        )
        reviewed += is_reviewed
        ready += is_ready
        states.append(state)

    editable = sum(value == "editable" for value in scopes.values())
    return {
        "schema": "localization-review-coverage-v1",
        "require_two_pass": require_two_pass,
        "rows": len(rows),
        "scope_counts": dict(sorted(Counter(scopes.values()).items())),
        "status_counts": dict(sorted(Counter(item["status"] for item in states).items())),
        "editable_rows": editable,
        "current_full_review_rows": reviewed,
        "ready_rows": ready,
        "integrity_ok": not problems,
        "coverage_complete": not problems and ready == editable,
        "problems": problems,
        "row_status": states,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--id-field", default="id")
    parser.add_argument("--source-field", default="original_text")
    parser.add_argument("--translation-field", default="translation_final")
    parser.add_argument("--scope-field", default="scope")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--require-two-pass", action="store_true")
    args = parser.parse_args()
    try:
        if args.report and args.report.resolve() in (args.csv.resolve(), args.ledger.resolve()):
            raise ValueError("report must not overwrite an input file")
        snapshots = {"csv": args.csv.read_bytes(), "ledger": args.ledger.read_bytes()}
        with io.StringIO(snapshots["csv"].decode("utf-8-sig"), newline="") as handle:
            reader = csv.DictReader(handle)
            fields = reader.fieldnames or []
            if len(fields) != len(set(fields)):
                raise ValueError("duplicate CSV columns")
            required = {args.id_field, args.source_field, args.translation_field}
            if not required <= set(fields):
                raise ValueError("missing CSV columns: " + ", ".join(sorted(required - set(fields))))
            rows = list(reader)
            if any(None in row or any(value is None for value in row.values()) for row in rows):
                raise ValueError("CSV row width does not match header")
        report = audit(
            rows,
            load_ledger(args.ledger, snapshots["ledger"]),
            id_field=args.id_field,
            source_field=args.source_field,
            translation_field=args.translation_field,
            scope_field=args.scope_field,
            require_two_pass=args.require_two_pass,
        )
        report["inputs"] = {
            name: {"path": str(path.resolve()), "sha256": hashlib.sha256(snapshots[name]).hexdigest()}
            for name, path in (("csv", args.csv), ("ledger", args.ledger))
        }
        rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return int(not report["integrity_ok"] or (args.require_complete and not report["coverage_complete"]))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
