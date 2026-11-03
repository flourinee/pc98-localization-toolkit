#!/usr/bin/env python3
"""Validate PC-98 text CSVs and audit reserved codes. Rebuild with a verified engine adapter."""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import Iterable, Mapping, TypedDict

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args


REQUIRED_FIELDS = {"file", "offset", "length", "raw_hex", "original_text"}
CODE_FIELDS = ("code", "code_hex", "sjis_hex", "bytes_hex", "encoded_hex")


class ParsedRow(TypedDict):
    line: int
    id: str
    file: Path
    offset: int
    length: int
    raw: bytes
    source: dict[str, str]


class ToolError(RuntimeError):
    pass


def integer(value: str) -> int:
    return int(value.strip(), 0)


def safe_relative(value: str) -> Path:
    normalized = value.replace("\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ToolError(f"unsafe relative file path: {value!r}")
    if ":" in path.parts[0]:
        raise ToolError(f"unsafe drive-qualified file path: {value!r}")
    return Path(*path.parts)


def parse_hex(value: str, label: str) -> bytes:
    try:
        return bytes.fromhex(value)
    except ValueError as exc:
        raise ToolError(f"invalid hex in {label}: {value!r}") from exc


def load_rows(path: Path) -> list[ParsedRow]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        missing = REQUIRED_FIELDS - fields
        if missing:
            raise ToolError("CSV is missing required fields: " + ", ".join(sorted(missing)))
        rows: list[ParsedRow] = []
        seen_ids: set[str] = set()
        for line, source in enumerate(reader, start=2):
            if None in source or any(value is None for value in source.values()):
                raise ToolError(f"CSV line {line}: row width differs from header")
            relative = safe_relative(source["file"] or "")
            try:
                offset = integer(source["offset"] or "")
                length = integer(source["length"] or "")
            except ValueError as exc:
                raise ToolError(f"CSV line {line}: invalid offset or length") from exc
            if offset < 0 or length < 0:
                raise ToolError(f"CSV line {line}: offset and length must be nonnegative")
            raw = parse_hex(source["raw_hex"] or "", f"CSV line {line} raw_hex")
            if len(raw) != length:
                raise ToolError(
                    f"CSV line {line}: length={length}, but raw_hex contains {len(raw)} bytes"
                )
            row_id = (source.get("id") or f"{relative.as_posix()}:0x{offset:X}").strip()
            if row_id in seen_ids:
                raise ToolError(f"CSV line {line}: duplicate id {row_id!r}")
            seen_ids.add(row_id)
            rows.append(
                {
                    "line": line,
                    "id": row_id,
                    "file": relative,
                    "offset": offset,
                    "length": length,
                    "raw": raw,
                    "source": source,
                }
            )
    validate_nonoverlap(rows)
    return rows


def validate_nonoverlap(rows: Iterable[ParsedRow]) -> None:
    grouped: dict[Path, list[ParsedRow]] = defaultdict(list)
    for row in rows:
        grouped[row["file"]].append(row)
    for relative, items in grouped.items():
        cursor = -1
        for row in sorted(items, key=lambda item: item["offset"]):
            offset = row["offset"]
            if offset < cursor:
                raise ToolError(f"overlapping CSV spans in {relative} at 0x{offset:X}")
            cursor = offset + row["length"]


def verify_source(rows: Iterable[ParsedRow], source_root: Path) -> int:
    cache: dict[Path, bytes] = {}
    count = 0
    for row in rows:
        relative = row["file"]
        if relative not in cache:
            path = source_root / relative
            if not path.is_file():
                raise ToolError(f"source file does not exist: {path}")
            cache[relative] = path.read_bytes()
        data = cache[relative]
        offset = row["offset"]
        raw = row["raw"]
        if data[offset : offset + len(raw)] != raw:
            raise ToolError(f"source bytes disagree with CSV for {row['id']} at 0x{offset:X}")
        count += 1
    return count


def load_map(path: Path | None) -> dict[str, bytes]:
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    result: dict[str, bytes] = {}
    if isinstance(data, dict) and isinstance(data.get("entries"), list):
        entries = data["entries"]
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            char = entry.get("char") or entry.get("character")
            code = next((entry.get(key) for key in CODE_FIELDS if entry.get(key)), None)
            if isinstance(char, str) and len(char) == 1 and isinstance(code, str):
                result[char] = parse_hex(code, f"map entry for {char!r}")
    elif isinstance(data, dict):
        for char, code in data.items():
            if isinstance(char, str) and len(char) == 1 and isinstance(code, str):
                result[char] = parse_hex(code, f"map entry for {char!r}")
    if not result:
        raise ToolError(f"no character mappings found in {path}")
    reverse: dict[bytes, str] = {}
    for char, code in result.items():
        if not code:
            raise ToolError(f"empty mapping for {char!r}")
        if code in reverse and reverse[code] != char:
            raise ToolError(
                f"duplicate mapped code {code.hex().upper()} for {reverse[code]!r} and {char!r}"
            )
        reverse[code] = char
    return result


def load_reserved(values: list[str], json_path: Path | None) -> list[tuple[str, bytes]]:
    result = [(f"command-line:{value}", parse_hex(value, "--reserved-hex")) for value in values]
    if json_path is not None:
        data = json.loads(json_path.read_text(encoding="utf-8-sig"))
        entries = data.get("reserved_sequences", data) if isinstance(data, dict) else data
        if not isinstance(entries, list):
            raise ToolError("reserved JSON must be a list or contain reserved_sequences")
        for index, entry in enumerate(entries):
            if isinstance(entry, str):
                result.append((f"reserved[{index}]", parse_hex(entry, f"reserved[{index}]")))
            elif isinstance(entry, dict) and isinstance(entry.get("hex"), str):
                result.append(
                    (
                        str(entry.get("name") or f"reserved[{index}]"),
                        parse_hex(entry["hex"], f"reserved[{index}].hex"),
                    )
                )
            else:
                raise ToolError(f"invalid reserved sequence at index {index}")
    unique: dict[bytes, str] = {}
    for name, code in result:
        if not code:
            raise ToolError(f"reserved sequence {name!r} cannot be empty")
        unique.setdefault(code, name)
    return [(name, code) for code, name in unique.items()]


def encode_text(text: str, mapping: dict[str, bytes], encoding: str) -> tuple[bytes, list[bytes]]:
    output = bytearray()
    units: list[bytes] = []
    for char in text:
        try:
            unit = mapping[char] if char in mapping else char.encode(encoding)
        except UnicodeEncodeError as exc:
            raise ToolError(f"character {char!r} is not mapped and cannot encode as {encoding}") from exc
        output.extend(unit)
        units.append(unit)
    return bytes(output), units


def collision_messages(
    encoded: bytes, units: list[bytes], reserved: list[tuple[str, bytes]]
) -> list[str]:
    messages: list[str] = []
    boundaries: set[int] = set()
    cursor = 0
    for unit in units:
        boundaries.add(cursor)
        cursor += len(unit)
    for name, code in reserved:
        search = 0
        while True:
            index = encoded.find(code, search)
            if index < 0:
                break
            where = "text boundary" if index in boundaries else "inside encoded unit"
            messages.append(f"{name} [{code.hex(' ').upper()}] at +0x{index:X} ({where})")
            search = index + 1
    return messages


def selected_text(row: ParsedRow, field: str) -> str:
    source = row["source"]
    if field not in source:
        raise ToolError(f"CSV has no requested translation field {field!r}")
    return str(source.get(field) or "")


def audit_rows(
    rows: list[ParsedRow],
    field: str,
    mapping: dict[str, bytes],
    encoding: str,
    reserved: list[tuple[str, bytes]],
) -> tuple[int, list[str]]:
    checked = 0
    problems: list[str] = []
    for row in rows:
        text = selected_text(row, field)
        if not text:
            continue
        checked += 1
        encoded, units = encode_text(text, mapping, encoding)
        for message in collision_messages(encoded, units, reserved):
            problems.append(f"{row['id']}: {message}")
    return checked, problems


def write_report(path: Path | None, report: Mapping[str, object]) -> None:
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def command_validate(args: argparse.Namespace) -> int:
    rows = load_rows(args.csv)
    verified = verify_source(rows, args.source_root) if args.source_root else 0
    report = {"rows": len(rows), "source_spans_verified": verified, "ok": True}
    write_report(args.report, report)
    print(json.dumps(report, ensure_ascii=False))
    return 0


def command_audit(args: argparse.Namespace) -> int:
    rows = load_rows(args.csv)
    mapping = load_map(args.map)
    reserved = load_reserved(args.reserved_hex, args.reserved_json)
    checked, problems = audit_rows(rows, args.field, mapping, args.encoding, reserved)
    if not reserved:
        problems.append("OP specification is absent: an empty reserved-code set cannot pass collision screening")
    report = {"rows": len(rows), "translations_checked": checked, "problems": problems, "ok": not problems,
              "scope": "Reserved-byte candidate screening only; audit_ops.py must verify actual parser consumption and source controls.",
              "op_static_verified": False}
    write_report(args.report, report)
    print(json.dumps(report, ensure_ascii=False))
    return 1 if problems else 0




def add_encoding_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--field", default="translation_final")
    parser.add_argument("--map", type=Path)
    parser.add_argument("--encoding", default="shift_jis")
    parser.add_argument("--reserved-hex", action="append", default=[])
    parser.add_argument("--reserved-json", type=Path)
    parser.add_argument("--report", type=Path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="validate CSV structure and source spans")
    validate.add_argument("--csv", type=Path, required=True)
    validate.add_argument("--source-root", type=Path)
    validate.add_argument("--report", type=Path)
    validate.set_defaults(func=command_validate)

    audit = subparsers.add_parser("audit", help="encode translations and flag reserved byte sequences")
    audit.add_argument("--csv", type=Path, required=True)
    add_encoding_options(audit)
    audit.set_defaults(func=command_audit)

    return parser


def main() -> int:
    parser = build_parser()
    args = configured_args(parser, "build-pc98-text-toolchain", "pc98_text_tool.py")
    try:
        return int(args.func(args))
    except Exception as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
