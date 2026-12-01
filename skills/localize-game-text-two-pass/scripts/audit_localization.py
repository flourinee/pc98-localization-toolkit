#!/usr/bin/env python3
"""Audit final translations, terminology, placeholders, punctuation, and bytes."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence


DEFAULT_PLACEHOLDERS = r"\{[^{}]+\}|%[A-Za-z0-9_]+|\\[A-Za-z]+|<[^<>]+>"
DUPLICATE_PUNCTUATION = ("。。", "！！", "？？", "……。", "？！。", "！？。")


class AuditError(ValueError):
    pass


def integer(value: Any) -> int:
    if isinstance(value, int):
        return value
    return int(str(value).strip(), 0)


def load_map(path: Path | None) -> dict[str, bytes]:
    if path is None:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    entries = data.get("entries") if isinstance(data, dict) else None
    result: dict[str, bytes] = {}
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            char = entry.get("char")
            code = entry.get("code") or entry.get("sjis_hex") or entry.get("bytes_hex")
            if isinstance(char, str) and len(char) == 1 and isinstance(code, str):
                result[char] = bytes.fromhex(code)
    elif isinstance(data, dict):
        for char, code in data.items():
            if isinstance(char, str) and len(char) == 1 and isinstance(code, str):
                result[char] = bytes.fromhex(code)
    if not result:
        raise AuditError(f"no character mappings found in {path}")
    return result


def encode(text: str, mapping: dict[str, bytes], encoding: str) -> bytes:
    output = bytearray()
    for char in text:
        try:
            output.extend(mapping.get(char) or char.encode(encoding))
        except UnicodeEncodeError as exc:
            raise AuditError(f"unencodable character {char!r}") from exc
    return bytes(output)


def load_terms(path: Path | None) -> list[tuple[str, str]]:
    if path is None:
        return []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        source_field = next((name for name in ("source", "original", "原文", "日文") if name in fields), None)
        target_field = next((name for name in ("suggested_translation", "approved_translation", "建议译名", "译名") if name in fields), None)
        if not source_field or not target_field:
            raise AuditError("terminology CSV lacks source and suggested/approved translation columns")
        return [
            (row[source_field].strip(), row[target_field].strip())
            for row in reader
            if row[source_field].strip() and row[target_field].strip()
        ]


def visible_controls_from_data(data: Any) -> dict[tuple[str, int], str]:
    result: dict[tuple[str, int], str] = {}
    files = data.get("files", []) if isinstance(data, dict) else []
    for file_entry in files:
        if not isinstance(file_entry, dict):
            continue
        file_name = str(file_entry.get("file") or file_entry.get("name") or "")
        records = file_entry.get("records", file_entry.get("controls", []))
        if not isinstance(records, list):
            continue
        for record in records:
            if not isinstance(record, dict) or record.get("kind") == "text":
                continue
            visible = record.get("visible_output") or record.get("rendered_text")
            if isinstance(visible, str) and visible:
                result[(file_name.replace("\\", "/"), int(record["offset"]))] = visible
    return result


def load_visible_controls(path: Path | None) -> dict[tuple[str, int], str]:
    if path is None:
        return {}
    return visible_controls_from_data(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def audit_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    terms: Sequence[tuple[str, str]] = (),
    controls: Mapping[tuple[str, int], str] | None = None,
    mapping: dict[str, bytes] | None = None,
    encoding: str = "shift_jis",
    first_field: str = "translation_first",
    final_field: str = "translation_polished",
    require_two_pass: bool = False,
    placeholder_regex: str | None = DEFAULT_PLACEHOLDERS,
    max_total_bytes: int | None = None,
) -> dict[str, Any]:
    pattern = re.compile(placeholder_regex or DEFAULT_PLACEHOLDERS)
    char_map = mapping or {}
    visible_controls = controls or {}
    problems: list[dict[str, Any]] = []
    total_bytes = 0
    for row in rows:
        original = str(row["original_text"])
        first = str(row.get(first_field) or "")
        final = str(row.get(final_field) or "")
        row_id = str(row.get("id") or f"{row['file']}:{row['offset']}")
        if require_two_pass and original and not first:
            problems.append({"id": row_id, "kind": "missing_first_pass"})
        if original and not final:
            problems.append({"id": row_id, "kind": "missing_polished_pass"})
            continue
        if Counter(m.group() for m in pattern.finditer(original)) != Counter(m.group() for m in pattern.finditer(final)):
            problems.append({"id": row_id, "kind": "placeholder_mismatch"})
        if [c for c in original if ord(c) < 32 or ord(c) == 127] != [c for c in final if ord(c) < 32 or ord(c) == 127]:
            problems.append({"id": row_id, "kind": "literal_control_sequence_mismatch"})
        for source, approved in terms:
            if source in original and approved not in final:
                problems.append({"id": row_id, "kind": "terminology", "source": source, "expected": approved})
        for punctuation in DUPLICATE_PUNCTUATION:
            if punctuation in final:
                problems.append({"id": row_id, "kind": "duplicate_punctuation", "value": punctuation})
        encoded = encode(final, char_map, encoding)
        total_bytes += len(encoded)
        raw_limit = row.get("byte_limit")
        byte_limit = "" if raw_limit is None else str(raw_limit).strip()
        if byte_limit and len(encoded) > integer(byte_limit):
            problems.append({"id": row_id, "kind": "row_byte_limit", "actual": len(encoded), "limit": integer(byte_limit)})
        file_name = str(row["file"]).replace("\\", "/")
        next_offset = integer(row["offset"]) + integer(row["length"])
        visible = visible_controls.get((file_name, next_offset), "")
        if visible and final.endswith(visible):
            problems.append({"id": row_id, "kind": "literal_control_punctuation_duplicate", "value": visible, "control_offset": next_offset})
    if max_total_bytes is not None and total_bytes > max_total_bytes:
        problems.append({"kind": "total_byte_limit", "actual": total_bytes, "limit": max_total_bytes})
    return {"rows": len(rows), "encoded_text_bytes": total_bytes, "problems": problems, "ok": not problems}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--terminology", type=Path)
    parser.add_argument("--controls", type=Path)
    parser.add_argument("--map", type=Path)
    parser.add_argument("--encoding", default="shift_jis")
    parser.add_argument("--first-field", default="translation_first")
    parser.add_argument("--require-two-pass", action="store_true", help="Legacy explicit two-translation check; not needed for translation plus proofreading")
    parser.add_argument("--final-field", default="translation_polished")
    parser.add_argument("--placeholder-regex", default=DEFAULT_PLACEHOLDERS)
    parser.add_argument("--max-total-bytes", type=int)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        terms = load_terms(args.terminology)
        controls = load_visible_controls(args.controls)
        mapping = load_map(args.map)
        with args.csv.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = set(reader.fieldnames or [])
            required = {"file", "offset", "length", "original_text", args.final_field}
            if args.require_two_pass:
                required.add(args.first_field)
            missing = required - fields
            if missing:
                raise AuditError("translation CSV is missing: " + ", ".join(sorted(missing)))
            rows = list(reader)
        report = audit_rows(
            rows,
            terms=terms,
            controls=controls,
            mapping=mapping,
            encoding=args.encoding,
            first_field=args.first_field,
            final_field=args.final_field,
            require_two_pass=args.require_two_pass,
            placeholder_regex=args.placeholder_regex,
            max_total_bytes=args.max_total_bytes,
        )
        rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 1 if report["problems"] else 0
    except (AuditError, ValueError, OSError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
