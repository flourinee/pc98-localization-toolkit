#!/usr/bin/env python3
"""Run terminology, mechanical and review-evidence checks without approving translations."""

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))

SIBLINGS = Path(__file__).resolve().parents[2]
from pc98_options import ConfiguredParser, configured_args, validate_review_options
from pc98_toolkit import report_logs
from pc98_toolkit.audit_localization import (
    DEFAULT_PLACEHOLDERS,
    AuditError,
    audit_rows,
    load_map,
    visible_controls_from_data,
)
from pc98_toolkit.audit_ops import validate_report as validate_op_report
from pc98_toolkit.audit_review_ledger import audit as audit_ledger
from pc98_toolkit.audit_review_ledger import load_ledger
from pc98_toolkit.io import CLI_ERRORS
from pc98_toolkit.text_manifest import atomic_json, digest, effective_records, fingerprint, load, read_json
from terminology import audit_terms
from translation_context import audit_full_read

PROJECTED_FIELDS = (
    "id",
    "file",
    "offset",
    "length",
    "original_text",
    "translation_draft",
    "translation_final",
    "scope",
    "scope_reason",
    "byte_limit",
)


def _project_row(row: Mapping[str, Any]) -> dict[str, str]:
    projected = {key: "" if row.get(key) is None else str(row.get(key)) for key in PROJECTED_FIELDS}
    projected["translation_final"] = row["translation_final"]
    return projected


def audit(
    manifest,
    terminology,
    ledger=None,
    *,
    overrides=(),
    font_map=None,
    placeholder_regex=None,
    max_total_bytes=None,
    encoding="shift_jis",
    translation_subagents=True,
    skip_second_pass_and_review=False,
    require_full_read=False,
    op_report=None,
    require_two_pass=False,
    require_independent_review=None,
):
    effective_independent = (
        not skip_second_pass_and_review if require_independent_review is None else require_independent_review
    )
    validate_review_options(
        {
            "skip_second_pass_and_review": skip_second_pass_and_review,
            "require_two_pass": require_two_pass,
            "require_independent_review": effective_independent,
            "require_full_read": require_full_read,
        }
    )
    if not skip_second_pass_and_review and ledger is None:
        raise ValueError(
            "review mode requires --ledger; select skip_second_pass_and_review for a mechanical-only audit"
        )
    data = load(manifest)
    rows = effective_records(data, overrides)
    terms = audit_terms(read_json(terminology), rows)
    if placeholder_regex is None:
        placeholder_regex = DEFAULT_PLACEHOLDERS
    projected_all = [_project_row(row) for row in rows]
    projected_editable = [row for row in projected_all if row["scope"] == "editable"]
    try:
        mechanical: dict[str, Any] = audit_rows(
            projected_editable,
            controls=visible_controls_from_data(data),
            mapping=load_map(Path(font_map)) if font_map else None,
            encoding=encoding,
            first_field="translation_draft",
            final_field="translation_final",
            require_two_pass=require_two_pass,
            placeholder_regex=placeholder_regex,
            max_total_bytes=max_total_bytes,
        )
    except AuditError as error:
        mechanical = {"ok": False, "error": str(error)}
    records: list[dict[str, Any]] = []
    if skip_second_pass_and_review:
        review: dict[str, Any] = {"status": "skipped_by_request", "coverage_complete": False, "ok": False}
    else:
        ledger_path = Path(ledger)
        ledger_bytes = ledger_path.read_bytes()
        try:
            records = load_ledger(ledger_path, ledger_bytes)
            review = audit_ledger(projected_all, records, require_two_pass=require_two_pass)
            review["inputs"] = {
                "csv": {
                    "role": "derived_effective_text",
                    "sha256": fingerprint(projected_all),
                    "source": "manifest plus ordered overrides",
                    "fields": list(PROJECTED_FIELDS),
                    "rows": len(rows),
                },
                "ledger": {"path": str(ledger_path.resolve()), "sha256": digest(ledger_bytes)},
            }
        except ValueError as error:
            review = {"ok": False, "integrity_ok": False, "coverage_complete": False, "error": str(error)}
    independent = {
        r.get("id"): bool(
            r.get("translation_agent") and r.get("review_agent") and r["translation_agent"] != r["review_agent"]
        )
        for r in records
    }
    missing = [r["id"] for r in rows if r["scope"] == "editable" and not independent.get(r["id"])]
    paths = (
        [manifest, terminology, *overrides]
        + ([ledger] if not skip_second_pass_and_review else [])
        + ([font_map] if font_map else [])
        + ([op_report] if op_report else [])
    )
    reviewed = not skip_second_pass_and_review and review.get("coverage_complete", False)
    full_read: dict[str, Any] = (
        {"ok": False, "status": "skipped_by_request", "missing": [], "invalid": []}
        if skip_second_pass_and_review
        else audit_full_read(data, read_json(terminology), records, ledger)
    )
    mechanical_ok = terms["ok"] and mechanical.get("ok", False)
    ops = validate_op_report(op_report, data, overrides, encoding=encoding, font_map=font_map)
    selected_review_ok = skip_second_pass_and_review or (
        reviewed and (not effective_independent or not missing) and (not require_full_read or full_read["ok"])
    )
    return {
        "format": "pc98-translation-audit-v1",
        "inputs": [{"path": str(Path(p).resolve()), "sha256": digest(Path(p).read_bytes())} for p in paths]
        + full_read.get("inputs", [])
        + ops.get("inputs", []),
        "settings": {
            "target_encoding": encoding,
            "placeholder_regex": placeholder_regex,
            "max_total_bytes": max_total_bytes,
            "override_order": [str(Path(p).resolve()) for p in overrides],
            "translation_subagents": translation_subagents,
            "skip_second_pass_and_review": skip_second_pass_and_review,
            "require_full_read": require_full_read,
            "require_two_pass": require_two_pass,
            "require_independent_review": effective_independent,
        },
        "terminology": terms,
        "mechanical": mechanical,
        "review_evidence": review,
        "independent_review_missing": missing,
        "review_complete": reviewed and selected_review_ok,
        "independent_review_complete": reviewed and not missing and (not require_full_read or full_read["ok"]),
        "full_read_evidence": full_read,
        "full_read_required": require_full_read and not skip_second_pass_and_review,
        "independent_review_required": effective_independent,
        "two_pass_required": require_two_pass,
        "completion_scope": "mechanical-only"
        if skip_second_pass_and_review
        else "independent-review"
        if effective_independent
        else "quality-review",
        "op_static": ops,
        "static_checks_complete": mechanical_ok and ops["ok"],
        "ok": mechanical_ok and selected_review_ok and ops["ok"],
    }


def main():
    p = ConfiguredParser(description=__doc__)
    for flag in ("manifest", "terminology", "report"):
        p.add_argument("--" + flag, type=Path, required=True)
    p.add_argument("--ledger", type=Path)
    p.add_argument("--op-report", type=Path)
    p.add_argument("--overrides", type=Path, action="append", default=[])
    p.add_argument("--map", type=Path)
    p.add_argument("--encoding", default="shift_jis")
    p.add_argument("--placeholder-regex")
    p.add_argument("--max-total-bytes", type=int)
    p.add_argument("--translation-subagents", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--skip-second-pass-and-review", action=argparse.BooleanOptionalAction, default=False)
    for method in ("two-pass", "full-read"):
        p.add_argument("--require-" + method, action=argparse.BooleanOptionalAction, default=False)
    p.add_argument("--require-independent-review", action=argparse.BooleanOptionalAction, default=None)
    report_logs.add_log_options(p)
    a = configured_args(p, "translate-pc98-text", "audit_translation.py")
    try:
        report_logs.preflight(a, a.report)
        inputs = (
            [a.manifest, a.terminology, *a.overrides]
            + ([a.ledger] if a.ledger else [])
            + ([a.map] if a.map else [])
            + ([a.op_report] if a.op_report else [])
        )
        if a.report.resolve() in {x.resolve() for x in inputs}:
            raise ValueError("report must differ from inputs")
        report = audit(
            a.manifest,
            a.terminology,
            a.ledger,
            overrides=a.overrides,
            font_map=a.map,
            placeholder_regex=a.placeholder_regex,
            max_total_bytes=a.max_total_bytes,
            encoding=a.encoding,
            translation_subagents=a.translation_subagents,
            skip_second_pass_and_review=a.skip_second_pass_and_review,
            require_full_read=a.require_full_read,
            require_two_pass=a.pc98_options.get("require_two_pass", a.require_two_pass),
            require_independent_review=a.pc98_options.get("require_independent_review", a.require_independent_review),
            op_report=a.op_report,
        )
        if a.report.resolve() in {Path(item["path"]).resolve() for item in report["inputs"] if "path" in item}:
            raise ValueError("report must differ from inputs, including full-read context files")
        atomic_json(a.report, report)
        if a.log_dir or a.summary:
            report_logs.emit(report, a, a.report)
        else:
            print(json.dumps(report, ensure_ascii=False))
        return 0 if report["ok"] else 1
    except CLI_ERRORS as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
