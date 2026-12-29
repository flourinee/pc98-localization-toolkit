#!/usr/bin/env python3
"""Compare equal-offset binary regions and report contiguous difference runs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.io import CLI_ERRORS


def integer(value: str) -> int:
    return int(value, 0)


from pc98_toolkit.binary import difference_runs as difference_runs


def read_region(path: Path, start: int, length: int | None) -> bytes:
    with path.open("rb") as stream:
        if start + (length or 0) > stream.seek(0, 2):
            raise ValueError("requested interval exceeds an input file")
        stream.seek(start)
        return stream.read(length) if length is not None else stream.read()


def main() -> int:
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--start", type=integer, default=0)
    parser.add_argument("--length", type=integer)
    parser.add_argument("--expect-identical", action=argparse.BooleanOptionalAction)
    parser.add_argument("--json", action="store_true")
    args = configured_args(parser, "debug-pc98-dosbox-x", "compare_binary_regions.py")

    if args.start < 0 or (args.length is not None and args.length < 0):
        parser.error("--start and --length must be nonnegative")
    try:
        left = read_region(args.original, args.start, args.length)
        right = read_region(args.candidate, args.start, args.length)
    except CLI_ERRORS as exc:
        parser.error(str(exc))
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
    return 1 if runs else 0


if __name__ == "__main__":
    raise SystemExit(main())
