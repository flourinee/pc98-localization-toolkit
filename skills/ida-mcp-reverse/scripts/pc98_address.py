#!/usr/bin/env python3
"""Convert 16-bit x86 addresses, map them to files, and verify input hashes."""

from __future__ import annotations

import argparse
import sys
import json
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.binary import check_int
from pc98_toolkit.io import sha256_file


def integer(value: object) -> int:
    return check_int(int(value, 0) if isinstance(value, str) else value, "address", 0)


def physical(segment: int, offset: int, a20_mask: bool) -> int:
    check_int(segment, "segment", 0, 0xffff)
    check_int(offset, "offset", 0, 0xffff)
    value = (segment << 4) + offset
    return value & 0xFFFFF if a20_mask else value


def sha256(path: Path) -> str:
    return sha256_file(path).upper()


def command_convert(args: argparse.Namespace) -> int:
    linear = physical(args.segment, args.offset, args.a20_mask)
    canonical_segment = min(linear >> 4, 0xFFFF)
    canonical_offset = linear - (canonical_segment << 4)
    print(
        json.dumps(
            {
                "segment": f"0x{args.segment:04X}",
                "offset": f"0x{args.offset:04X}",
                "physical_linear": f"0x{linear:X}",
                "canonical": f"{canonical_segment:04X}:{canonical_offset:04X}",
                "a20_masked": args.a20_mask,
            },
            indent=2,
        )
    )
    return 0


def command_map(args: argparse.Namespace) -> int:
    data = json.loads(args.map.read_text(encoding="utf-8-sig"))
    segments = data.get("segments") if isinstance(data, dict) else None
    if not isinstance(segments, list):
        raise ValueError("mapping JSON must contain a segments list")
    address = physical(args.segment, args.offset, args.a20_mask)
    matches = []
    for entry in segments:
        if not isinstance(entry, dict) or not {"runtime_segment", "size", "file_offset"} <= entry.keys():
            raise ValueError("invalid segment record")
        base = integer(entry["file_offset"])
        runtime = physical(integer(entry["runtime_segment"]), integer(entry.get("runtime_offset", 0)), args.a20_mask)
        size = integer(entry["size"])
        delta = address - runtime
        if args.a20_mask:
            delta %= 1 << 20
        if 0 <= delta < size:
            file_offset = base + delta
            matches.append(
                {
                    "name": entry.get("name", "unnamed"),
                    "file_offset": f"0x{file_offset:X}",
                    "delta": f"0x{delta:X}",
                }
            )
    print(json.dumps({"physical_linear": f"0x{address:X}", "matches": matches}, indent=2))
    return 0 if matches else 1


def command_hash(args: argparse.Namespace) -> int:
    actual = sha256(args.file)
    ok = args.expected is None or actual == args.expected.replace(" ", "").upper()
    print(json.dumps({"file": str(args.file), "sha256": actual, "matches_expected": ok}, indent=2))
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    convert = sub.add_parser("convert")
    convert.add_argument("--segment", type=lambda value: int(value, 0), required=True)
    convert.add_argument("--offset", type=lambda value: int(value, 0), required=True)
    convert.add_argument("--a20-mask", action="store_true")
    convert.set_defaults(func=command_convert)
    mapping = sub.add_parser("file-from-map")
    mapping.add_argument("--map", type=Path, required=True)
    mapping.add_argument("--segment", type=lambda value: int(value, 0), required=True)
    mapping.add_argument("--offset", type=lambda value: int(value, 0), required=True)
    mapping.add_argument("--a20-mask", action="store_true")
    mapping.set_defaults(func=command_map)
    hashing = sub.add_parser("verify-hash")
    hashing.add_argument("--file", type=Path, required=True)
    hashing.add_argument("--expected")
    hashing.set_defaults(func=command_hash)
    args = parser.parse_args()
    try:
        return int(args.func(args))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
