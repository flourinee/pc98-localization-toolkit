#!/usr/bin/env python3
"""Compare equal-offset binary regions and report contiguous difference runs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args
from pc98_toolkit.io import CLI_ERRORS


def integer(value: str) -> int:
    return int(value, 0)


def difference_runs(left: bytes, right: bytes, base: int) -> list[dict[str, object]]:
    limit = max(len(left), len(right))
    runs: list[dict[str, object]] = []
    start: int | None = None
    for index in range(limit):
        a = left[index] if index < len(left) else None
        b = right[index] if index < len(right) else None
        if a != b and start is None:
            start = index
        if a == b and start is not None:
            runs.append(make_run(left, right, start, index, base))
            start = None
    if start is not None:
        runs.append(make_run(left, right, start, limit, base))
    return runs


def make_run(left: bytes, right: bytes, start: int, end: int, base: int) -> dict[str, object]:
    return {
        "offset": base + start,
        "length": end - start,
        "original_hex": left[start:end].hex(" "),
        "candidate_hex": right[start:end].hex(" "),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--start", type=integer, default=0)
    parser.add_argument("--length", type=integer)
    parser.add_argument("--expect-identical", action=argparse.BooleanOptionalAction)
    parser.add_argument("--json", action="store_true")
    args = configured_args(parser, "debug-pc98-dosbox-x", "compare_binary_regions.py")

    try:
        original = args.original.read_bytes()
        candidate = args.candidate.read_bytes()
    except CLI_ERRORS as exc:
        parser.error(str(exc))
    if args.start < 0:
        parser.error("--start cannot be negative")
    end = None if args.length is None else args.start + args.length
    if args.length is not None and args.length < 0:
        parser.error("--length cannot be negative")
    available = min(len(original), len(candidate))
    if args.start > available or (end is not None and end > available):
        parser.error('requested interval exceeds an input file')
    left = original[args.start:end]
    right = candidate[args.start:end]
    runs = difference_runs(left, right, args.start)
    report = {
        "original": str(args.original),
        "candidate": str(args.candidate),
        "start": args.start,
        "compared_length": max(len(left), len(right)),
        "original_sha256": hashlib.sha256(left).hexdigest(),
        "candidate_sha256": hashlib.sha256(right).hexdigest(),
        "identical": left == right,
        "difference_runs": runs,
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"identical={report['identical']} differences={len(runs)}")
        for run in runs:
            print(f"0x{run['offset']:X} len={run['length']}: {run['original_hex']} -> {run['candidate_hex']}")
    return 1 if args.expect_identical and runs else 0


if __name__ == "__main__":
    raise SystemExit(main())
