# SPDX-License-Identifier: GPL-2.0-only
"""Opt-in sidecar logs for toolkit reports. The original report remains authoritative."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .errors import require
from .io import digest, fingerprint, json_bytes, read_json, sha256_file

Row = dict[str, Any]
FORMAT = "pc98-report-logs-v1"
CHANNELS = ("issues", "events", "changes", "evidence", "review")
GROUPS = {
    "problems": "issues",
    "findings": "issues",
    "conflicts": "issues",
    "review_candidates": "issues",
    "events": "events",
    "actions": "events",
    "records": "changes",
    "changes": "changes",
    "inputs": "evidence",
    "review": "review",
    "row_status": "review",
    "windows": "review",
}


def _row(key: str, value: Any, context: Row) -> Row:
    item = value if isinstance(value, dict) else {"value": value}
    record = item.get("id", item.get("record_id", item.get("line", "")))
    kind = item.get("kind", item.get("problem", item.get("status", key)))
    return {
        **context,
        "kind": str(kind),
        "id": str(record),
        "file": str(item.get("file", item.get("stream", context.get("file", "")))),
        "page": str(item.get("page", context.get("page", ""))),
        "data": item,
    }


def _extra_report_issues(report: Mapping[str, Any], context: dict[str, Any]) -> Iterator[tuple[str, Row]]:
    if report.get("format") == "pc98-target-impact-v1":
        for target, facts in report["targets"].items():
            yield "changes", _row("target", {"id": target, **facts}, context)
            if facts.get("reason") == "capacity-exceeded":
                yield "issues", _row("capacity", {"id": target, **facts}, context)
        for target in report["removed_targets"]:
            yield "changes", _row("removed", {"id": target}, context)
    if report.get("full_read_required"):
        for key in ("missing", "invalid"):
            for item in report.get("full_read_evidence", {}).get(key, []):
                yield "issues", _row("full_read_" + key, item, context)
    if report.get("independent_review_required"):
        for missing in report.get("independent_review_missing", []):
            yield "issues", _row("independent_review_missing", {"id": missing}, context)
    for stage, reason in report.get("stale_stages", {}).items():
        yield "issues", _row("stale_stage", {"id": stage, "reason": reason}, context)
    if report.get("error"):
        yield "issues", _row("error", report["error"], context)
    elif report.get("ok") is False and report.get("status") not in (None, "skipped_by_request"):
        yield "issues", _row("status", {"status": report["status"]}, context)


def channels(report: Mapping[str, Any], **context: Any) -> Iterator[tuple[str, Row]]:
    """Only inspect known report sections. Never interpret a game's text or metadata as a report."""
    for key, channel in GROUPS.items():
        rows = report.get(key)
        if isinstance(rows, list):
            for value in rows:
                entry = _row(key, value, context)
                if key == "row_status" and entry["kind"] not in ("ready", "excluded"):
                    yield "issues", entry
                else:
                    yield channel, entry
    for key in ("mechanical", "terminology", "op_static", "review_evidence", "full_read_evidence", "layout", "audit"):
        nested = report.get(key)
        if isinstance(nested, dict):
            yield from channels(nested, **{**context, "section": key})
    for file in report.get("files", []):
        if isinstance(file, dict):
            yield from channels(file, **{**context, "file": file.get("file", "")})
    for i, route in enumerate(report.get("routes", [])):
        yield from channels(route, **{**context, "route": i})
    yield from _extra_report_issues(report, context)


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def preflight(args: argparse.Namespace, *outputs: Path) -> None:
    if args.log_dir:
        dest = args.log_dir.resolve()
        require(
            not dest.exists()
            and all(
                not out.resolve().is_relative_to(dest) and not dest.is_relative_to(out.resolve()) for out in outputs
            ),
            "log directory must be new and separate from output",
        )


def _brief(report: Mapping[str, Any], sha: str, location: Path, counts: Counter[str], first: list[Row]) -> Row:
    summary = {
        "ok": report.get("ok"),
        "ready": report.get("ready"),
        "status": str(report.get("status", ""))[:80],
        "report_sha256": sha,
        "location": str(location)[-240:],
        "counts": dict(counts),
        "first_issues": first,
    }
    if "evidence_policy" in report:
        summary["evidence_policy"] = report["evidence_policy"]
    for name in ("rows", "cases", "positions", "artifacts", "steps", "samples", "checked"):
        if type(report.get(name)) is int:
            summary[name] = report[name]
    while len(_compact(summary)) > 1900 and first:
        first.pop()
    return summary


def _count(channel: str, item: Row, counts: Counter[str], first: list[Row]) -> None:
    counts[channel] += 1
    if channel == "issues" and len(first) < 5:
        first.append({k: item[k][:48] for k in ("kind", "id", "file", "page")})


def write_logs(report: Mapping[str, Any], folder: Path, *, source: Path | None = None) -> Row:
    """Publish a new run as a unit. Do not overwrite or append to an earlier run."""
    require(not folder.exists(), "choose a new log directory")
    folder.parent.mkdir(parents=True, exist_ok=True)
    counts: Counter[str] = Counter()
    first: list[Row] = []
    with TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp) / "logs"
        stage.mkdir()
        if source is None:
            (stage / "report.json").write_bytes(json_bytes(report))
            sha = sha256_file(stage / "report.json")
        else:
            sha = sha256_file(source)
        with ExitStack() as files:
            writers = {
                k: files.enter_context((stage / f"{k}.jsonl").open("x", encoding="utf-8", newline="\n"))
                for k in CHANNELS
            }
            for channel, item in channels(report):
                writers[channel].write(_compact(item) + "\n")
                _count(channel, item, counts, first)
        summary = _brief(report, sha, folder, counts, first)
        index = {
            "format": FORMAT,
            "summary": summary,
            "source": str(source) if source else "report.json",
            "embedded": source is None,
            "files": {k: sha256_file(stage / f"{k}.jsonl") for k in CHANNELS},
        }
        (stage / "run.json").write_bytes(json_bytes(index))
        stage.rename(folder)
    return summary


def _index(folder: Path) -> Row:
    info: Row = read_json(folder / "run.json")
    require(info.get("format") == FORMAT, "unsupported log format")
    return info


def _rows(folder: Path, info: Row, channel: str, filters: Mapping[str, str]) -> Iterator[Row]:
    path = folder / f"{channel}.jsonl"
    require(sha256_file(path) == info["files"][channel], "log changed since publication")
    with path.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            if all(str(row.get(key)) == value for key, value in filters.items()):
                yield row


def _diff(old: Iterator[Row], new: Iterator[Row]) -> Iterator[Row]:
    # Count identical occurrences separately. File position in a log is not a record ID.
    old_counts = Counter(_compact(row) for row in old)
    for row in new:
        key = _compact(row)
        if old_counts[key]:
            old_counts[key] -= 1
        else:
            yield {"change": "added", "item": row}
    for key in old_counts.elements():
        yield {"change": "removed", "item": json.loads(key)}


def view(
    folder: Path,
    mode: str = "summary",
    *,
    channel: str = "issues",
    limit: int = 20,
    cursor: str | None = None,
    filters: Mapping[str, str] | None = None,
    previous: Path | None = None,
    report: Path | None = None,
) -> Row:
    info = _index(folder)
    require(mode in ("summary", "issues", "detail", "full", "diff") and channel in CHANNELS, "unknown view or channel")
    if mode == "summary":
        return dict(info["summary"])
    if mode == "full":
        path = folder / "report.json" if info["embedded"] else report
        if path is None:
            raise ValueError("supply the original --report for a full external report")
        raw = path.read_bytes()
        require(digest(raw) == info["summary"]["report_sha256"], "different full report")
        return dict(json.loads(raw))
    if mode == "issues":
        channel = "issues"
    selectors = filters or {}
    require(1 <= limit <= 500, "limit must be between 1 and 500")
    rows = _rows(folder, info, channel, selectors)
    before = None
    if mode == "diff":
        if previous is None:
            raise ValueError("diff requires --previous")
        before = _index(previous)
        rows = _diff(_rows(previous, before, channel, selectors), rows)
    identity = fingerprint([info, before, mode, channel, selectors])
    start = 0
    if cursor is not None:
        key, _, position = cursor.partition(".")
        require(key == identity and position.isdecimal(), "stale page or different selection")
        start = int(position)
    items = []
    total = 0
    for row in rows:
        if start <= total < start + limit:
            items.append(row)
        total += 1
    require(start <= total, "page outside result")
    end = start + len(items)
    return {"channel": channel, "total": total, "items": items, "next": f"{identity}.{end}" if end < total else None}


def add_log_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--log-dir", type=Path, help="New run directory for separate issue, event, evidence, change and review logs"
    )
    parser.add_argument("--summary", action="store_true", help="Print a short status instead of the full report")


def emit(report: Mapping[str, Any], args: argparse.Namespace, source: Path | None = None) -> None:
    """Print the compact view only when selected. Keep legacy stdout at each caller."""
    if args.log_dir:
        summary = write_logs(report, args.log_dir, source=source)
    else:
        if source is None:
            raise ValueError("summary requires a saved report or --log-dir")
        counts: Counter[str] = Counter()
        first: list[Row] = []
        for k, item in channels(report):
            _count(k, item, counts, first)
        summary = _brief(report, sha256_file(source), source, counts, first)
    print(_compact(summary))
