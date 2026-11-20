#!/usr/bin/env python3
"""Convert 16-bit x86 addresses, map them to files, and verify input hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def integer(value: object) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value, 0)
    raise ValueError(f"not an integer: {value!r}")


def physical(segment: int, offset: int, a20_mask: bool) -> int:
    if not 0 <= segment <= 0xFFFF or not 0 <= offset <= 0xFFFF:
        raise ValueError('segment and offset must fit 16 bits')
    value = (segment << 4) + offset
    return value & 0xFFFFF if a20_mask else value


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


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
        if not isinstance(entry, dict):
            continue
        runtime = physical(integer(entry["runtime_segment"]), integer(entry.get("runtime_offset", 0)), args.a20_mask)
        size = integer(entry["size"])
        delta = address - runtime
        if args.a20_mask:
            delta %= 1 << 20
        if 0 <= delta < size:
            file_offset = integer(entry["file_offset"]) + delta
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
