#!/usr/bin/env python3
"""Compare semantic PC-98 engine event traces and report the first divergence."""

from __future__ import annotations

import argparse
import difflib
import json
from pathlib import Path
from typing import Any

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.io import CLI_ERRORS


DEFAULT_IGNORED = {"timestamp", "timestamp_ms", "runtime_address", "runtime_cs", "runtime_ip", "file_offset", "index"}


def load_events(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    events = data.get("events") if isinstance(data, dict) else data
    if not isinstance(events, list) or not all(isinstance(item, dict) for item in events):
        raise ValueError(f"{path}: expected an event array or an object containing events")
    return events


def normalize(value: Any, ignored: set[str], ignore_text: bool) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key in ignored:
                continue
            if ignore_text and key in {"text", "decoded_text", "rendered_text"}:
                result[key] = "<localized-text>"
            else:
                result[key] = normalize(item, ignored, ignore_text)
        return result
    if isinstance(value, list):
        return [normalize(item, ignored, ignore_text) for item in value]
    return value


def signature(event: dict[str, Any], ignored: set[str], ignore_text: bool) -> str:
    return json.dumps(normalize(event, ignored, ignore_text), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def describe(event: dict[str, Any] | None) -> dict[str, Any] | None:
    if event is None:
        return None
    return {
        key: event.get(key)
        for key in ("index", "kind", "name", "opcode_hex", "file_offset", "parameters", "state_before", "state_after")
        if key in event
    }


def main() -> int:
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--ignore-field", action="append", default=[])
    parser.add_argument("--base-ignore-field", action="append", default=sorted(DEFAULT_IGNORED))
    parser.add_argument("--compare-addresses", action=argparse.BooleanOptionalAction)
    parser.add_argument("--compare-text", action=argparse.BooleanOptionalAction)
    parser.add_argument("--report", type=Path)
    args = configured_args(parser, "debug-pc98-dosbox-x", "compare_event_traces.py")
    try:
        if args.report and args.report.resolve() in {args.original.resolve(), args.candidate.resolve()}:
            raise ValueError("report must not overwrite input traces")
        original = load_events(args.original)
        candidate = load_events(args.candidate)
    except CLI_ERRORS as exc:
        parser.error(str(exc))
    ignored = set(args.ignore_field)
    if not args.compare_addresses:
        ignored.update(args.base_ignore_field)
    left = [signature(event, ignored, not args.compare_text) for event in original]
    right = [signature(event, ignored, not args.compare_text) for event in candidate]
    matcher = difflib.SequenceMatcher(a=left, b=right, autojunk=False)
    differences = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        differences.append(
            {
                "operation": tag,
                "original_range": [i1, i2],
                "candidate_range": [j1, j2],
                "original_first": describe(original[i1] if i1 < i2 else None),
                "candidate_first": describe(candidate[j1] if j1 < j2 else None),
            }
        )
    report = {
        "original_events": len(original),
        "candidate_events": len(candidate),
        "ignored_fields": sorted(ignored),
        "text_content_compared": args.compare_text,
        "differences": differences,
        "ok": not differences,
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 1 if differences else 0


if __name__ == "__main__":
    raise SystemExit(main())
