#!/usr/bin/env python3
"""Compare original/rebuilt trees and enforce PC-98 storage capacity limits."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args
from pc98_toolkit.io import CLI_ERRORS


def allocated(size: int, unit: int) -> int:
    return ((size + unit - 1) // unit) * unit if size else 0


def inventory(root: Path) -> dict[str, int]:
    if not root.is_dir():
        raise ValueError(f"not a directory: {root}")
    return {
        path.relative_to(root).as_posix(): path.stat().st_size
        for path in root.rglob("*")
        if path.is_file()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-root", type=Path, required=True)
    parser.add_argument("--rebuilt-root", type=Path, required=True)
    parser.add_argument("--allocation-unit", type=int, default=1)
    parser.add_argument("--capacity-bytes", type=int)
    parser.add_argument("--fixed-overhead", type=int, default=0)
    parser.add_argument("--max-growth", type=int, default=0)
    parser.add_argument("--report", type=Path)
    args = configured_args(parser, "build-pc98-release", "audit_capacity.py")
    if args.allocation_unit < 1 or args.fixed_overhead < 0:
        parser.error("allocation unit must be positive and overhead nonnegative")
    try:
        if args.report and any(args.report.resolve().is_relative_to(root.resolve()) for root in (args.original_root, args.rebuilt_root)):
            raise ValueError("report must be outside both input trees")
        original = inventory(args.original_root)
        rebuilt = inventory(args.rebuilt_root)
    except CLI_ERRORS as exc:
        parser.error(str(exc))
    paths = sorted(set(original) | set(rebuilt))
    changes = []
    for path in paths:
        before = original.get(path, 0)
        after = rebuilt.get(path, 0)
        if before != after or path not in original or path not in rebuilt:
            changes.append(
                {
                    "file": path,
                    "original_bytes": before if path in original else None,
                    "rebuilt_bytes": after if path in rebuilt else None,
                    "delta": after - before,
                }
            )
    original_bytes = sum(original.values())
    rebuilt_bytes = sum(rebuilt.values())
    original_allocated = sum(allocated(size, args.allocation_unit) for size in original.values())
    rebuilt_allocated = sum(allocated(size, args.allocation_unit) for size in rebuilt.values())
    growth = rebuilt_allocated - original_allocated
    used = rebuilt_allocated + args.fixed_overhead
    problems = []
    if growth > args.max_growth:
        problems.append(f"allocated growth {growth} exceeds maximum {args.max_growth}")
    if args.capacity_bytes is not None and used > args.capacity_bytes:
        problems.append(f"rebuilt allocation plus overhead {used} exceeds capacity {args.capacity_bytes}")
    report = {
        "allocation_unit": args.allocation_unit,
        "fixed_overhead": args.fixed_overhead,
        "original_files": len(original),
        "rebuilt_files": len(rebuilt),
        "original_bytes": original_bytes,
        "rebuilt_bytes": rebuilt_bytes,
        "original_allocated": original_allocated,
        "rebuilt_allocated": rebuilt_allocated,
        "allocated_growth": growth,
        "capacity_bytes": args.capacity_bytes,
        "used_with_overhead": used,
        "changes": changes,
        "problems": problems,
        "ok": not problems,
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
