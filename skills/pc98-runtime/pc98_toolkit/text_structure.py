#!/usr/bin/env python3
"""Separate known inline structure and restore it after plain-text proofreading."""

import argparse
import hashlib
import json
import re
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .audit_localization import DEFAULT_PLACEHOLDERS as DEFAULT_PLACEHOLDERS
from .io import atomic_text as write_new
from .io import protect_inputs

FORMAT = "localization-text-structure-v1"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def fingerprint(value: Any) -> str:
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def find_spans(source: str, pattern: str = DEFAULT_PLACEHOLDERS, symbols: Sequence[str] = ()) -> list[dict[str, Any]]:
    """Use the project's known token grammar; ordinary punctuation is not removed."""
    if not isinstance(source, str):
        raise ValueError("source must be text")
    if any(not isinstance(symbol, str) or not symbol for symbol in symbols):
        raise ValueError("structural symbols must be nonempty strings")
    alternatives = ["(?:" + pattern + ")"]
    alternatives += [re.escape(symbol) for symbol in sorted(set(symbols), key=len, reverse=True)]
    alternatives += [r"[\x00-\x1f\x7f]+"]
    matches = list(re.finditer("|".join(alternatives), source))
    if any(match.start() == match.end() for match in matches):
        raise ValueError("structure pattern must not match empty spans")
    return [{"start": match.start(), "end": match.end(), "kind": "inline"} for match in matches]


def split_text(
    source: str,
    *,
    record_id: str | None = None,
    spans: list[dict[str, Any]] | None = None,
    pattern: str = DEFAULT_PLACEHOLDERS,
    symbols: Sequence[str] = (),
) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be text")
    if record_id is not None and (not isinstance(record_id, str) or not record_id):
        raise ValueError("record_id must be a nonempty string or null")
    source.encode("utf-8")
    if spans is None:
        spans = find_spans(source, pattern, symbols)
    if not isinstance(spans, list):
        raise ValueError("spans must be an array")
    normalized = []
    for span in spans:
        if not isinstance(span, dict) or set(span) - {"start", "end", "kind"}:
            raise ValueError("each span accepts start, end and optional kind")
        start, end = span.get("start"), span.get("end")
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(source):
            raise ValueError("invalid source span")
        kind = span.get("kind", "inline")
        if not isinstance(kind, str) or not kind:
            raise ValueError("span kind must be nonempty text")
        normalized.append((start, end, kind))
    normalized.sort()
    chunks: list[str] = []
    items: list[dict[str, int | str]] = []
    cursor = plain_length = 0
    for start, end, kind in normalized:
        if start < cursor:
            raise ValueError("structure spans overlap or repeat")
        chunk = source[cursor:start]
        chunks.append(chunk)
        plain_length += len(chunk)
        items.append(
            {
                "order": len(items),
                "kind": kind,
                "source_start": start,
                "source_end": end,
                "text_offset": plain_length,
                "raw": source[start:end],
            }
        )
        cursor = end
    chunks.append(source[cursor:])
    plain = "".join(chunks)
    result = {
        "format": FORMAT,
        "record_id": record_id,
        "offset_unit": "unicode_codepoint",
        "source_text": source,
        "source_sha256": digest(source),
        "plain_text": plain,
        "plain_sha256": digest(plain),
        "items": items,
    }
    result["structure_sha256"] = fingerprint(result)
    return result


def validate_structure(structure: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(structure, dict) or structure.get("format") != FORMAT:
        raise ValueError("unsupported structure map")
    if structure.get("structure_sha256") != fingerprint(
        {k: v for k, v in structure.items() if k != "structure_sha256"}
    ):
        raise ValueError("structure map fingerprint differs")
    items = structure.get("items")
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise ValueError("invalid structure items")
    try:
        expected = split_text(
            structure["source_text"],
            record_id=structure["record_id"],
            spans=[{"start": item["source_start"], "end": item["source_end"], "kind": item["kind"]} for item in items],
        )
    except (KeyError, TypeError) as exc:
        raise ValueError("incomplete structure map") from exc
    if structure != expected:
        raise ValueError("structure map disagrees with its original source")
    return structure


def ensure_plain(text: str, pattern: str = DEFAULT_PLACEHOLDERS, symbols: Sequence[str] = ()) -> None:
    if not isinstance(text, str):
        raise ValueError("plain translation must be text")
    if find_spans(text, pattern, symbols):
        raise ValueError("plain translation contains protected structure; review prose before reinsertion")
    text.encode("utf-8")


def _anchored_offsets(structure: dict[str, Any], text: str, anchors: dict[str, Any]) -> list[int]:
    if not isinstance(anchors, dict) or anchors.keys() - {str(i["order"]) for i in structure["items"]}:
        raise ValueError("unknown inline item")
    offsets: list[int] = []
    for item in structure["items"]:
        rule = anchors.get(str(item["order"]), "offset")
        if rule == "offset":
            position = min(item["text_offset"], len(text))
        elif rule == "start":
            position = 0
        elif rule == "end":
            position = len(text)
        elif type(rule) is int and 0 <= rule <= len(text):
            position = rule
        elif isinstance(rule, dict) and set(rule) in ({"before"}, {"after"}):
            key, word = next(iter(rule.items()))
            if not isinstance(word, str) or not word or text.find(word) < 0 or text.find(word) != text.rfind(word):
                raise ValueError(f"missing or ambiguous anchor for {item['order']}")
            position = text.index(word) + (len(word) if key == "after" else 0)
        else:
            raise ValueError("invalid or unconfirmed inline placement")
        if offsets and offsets[-1] > position:
            raise ValueError("inline anchor order changed")
        offsets.append(position)
    return offsets


def _anchor_risks(structure: dict[str, Any], text: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    """Flag unconfirmed offsets. A character position alone does not establish meaning."""
    source: str = structure["plain_text"]
    if source == text:
        return []

    def punctuation(value: str, index: int) -> bool:
        return 0 <= index < len(value) and unicodedata.category(value[index]).startswith("P")

    risks = []
    for item in structure["items"]:
        if str(item["order"]) in rules:
            continue
        pos = item["text_offset"]
        if pos > len(text):
            reason = "offset-overflow"
        elif pos == len(source) and pos != len(text):
            reason = "shifted-end"
        elif any(punctuation(source, i) != punctuation(text, i) for i in (pos - 1, pos)):
            reason = "punctuation-boundary"
        elif 0 < pos < len(source) or item["raw"].strip():
            reason = "translated-context"
        else:
            continue
        risks.append({"order": item["order"], "reason": reason})
    return risks


def restore_text(
    structure: dict[str, Any],
    reviewed_text: str,
    *,
    anchors: dict[str, Any] | None = None,
    strict_anchors: bool = False,
) -> dict[str, Any]:
    return restore_validated(
        validate_structure(structure), reviewed_text, anchors=anchors, strict_anchors=strict_anchors
    )


def restore_validated(
    structure: dict[str, Any],
    reviewed_text: str,
    *,
    anchors: dict[str, Any] | None = None,
    strict_anchors: bool = False,
) -> dict[str, Any]:
    if not isinstance(reviewed_text, str):
        raise ValueError("reviewed_text must be text")
    reviewed_text.encode("utf-8")
    length = len(reviewed_text)
    chunks: list[str] = []
    placements: list[dict[str, int | bool]] = []
    cursor = 0
    rules = {} if anchors is None else anchors
    offsets = _anchored_offsets(structure, reviewed_text, rules)
    risks = _anchor_risks(structure, reviewed_text, rules)
    if strict_anchors and risks:
        raise ValueError(f"{structure['record_id']}: explicit anchors required for {risks}")
    for item, offset in zip(structure["items"], offsets, strict=True):
        chunks.extend((reviewed_text[cursor:offset], item["raw"]))
        cursor = offset
        placements.append(
            {
                "order": item["order"],
                "requested_offset": item["text_offset"],
                "insert_offset": offset,
                "appended_for_overflow": item["text_offset"] > length and offset == length,
            }
        )
    chunks.append(reviewed_text[cursor:])
    return {
        "record_id": structure["record_id"],
        "text": "".join(chunks),
        "structure_sha256": structure["structure_sha256"],
        "plain_translation_sha256": digest(reviewed_text),
        "plain_length": length,
        "placements": placements,
        **({"anchor_risks": risks} if risks else {}),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    split = sub.add_parser("split")
    split.add_argument("--input", type=Path, required=True, help="JSON with source_text, optional id and exact spans")
    split.add_argument("--out", type=Path, required=True, help="New structure-map JSON")
    split.add_argument("--plain-out", type=Path, help="Optional new plain source text file")
    split.add_argument("--pattern", default=DEFAULT_PLACEHOLDERS)
    split.add_argument("--symbol", action="append", default=[])
    restore = sub.add_parser("restore")
    restore.add_argument("--structure", type=Path, required=True)
    restore.add_argument("--reviewed-text", type=Path, required=True)
    restore.add_argument("--out", type=Path, required=True)
    restore.add_argument("--report", type=Path)
    restore.add_argument("--anchors", type=Path, help="Explicit inline rules by item order")
    restore.add_argument("--strict-anchors", action="store_true", help="Require confirmation of risky inline offsets")
    args = parser.parse_args()
    try:
        outputs = (
            [args.out]
            + ([args.plain_out] if args.command == "split" and args.plain_out else [])
            + ([args.report] if args.command == "restore" and args.report else [])
        )
        if len({path.resolve() for path in outputs}) != len(outputs):
            raise ValueError("outputs must be distinct")
        for path in outputs:
            protect_inputs(
                path,
                [args.input]
                if args.command == "split"
                else [args.structure, args.reviewed_text] + ([args.anchors] if args.anchors else []),
            )
        if args.command == "split":
            data = json.loads(args.input.read_text(encoding="utf-8-sig"))
            result = split_text(
                data["source_text"],
                record_id=data.get("id"),
                spans=data.get("spans"),
                pattern=args.pattern,
                symbols=args.symbol,
            )
            write_new(args.out, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
            if args.plain_out:
                write_new(args.plain_out, result["plain_text"])
        else:
            structure = validate_structure(json.loads(args.structure.read_text(encoding="utf-8-sig")))
            # Keep exact newline sequences; text-mode universal newline conversion changes offsets.
            reviewed = args.reviewed_text.read_bytes().decode("utf-8-sig")
            if structure.get("plain_text", "").strip() and not reviewed.strip():
                raise ValueError("nonempty source prose cannot have an empty reviewed translation")
            rules = json.loads(args.anchors.read_bytes()) if args.anchors else None
            if args.anchors and not isinstance(rules, dict):
                raise ValueError("anchor rules must be an object")
            result = restore_validated(structure, reviewed, anchors=rules, strict_anchors=args.strict_anchors)
            write_new(args.out, result["text"])
            if args.report:
                write_new(args.report, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({"ok": True, "output": str(args.out)}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
