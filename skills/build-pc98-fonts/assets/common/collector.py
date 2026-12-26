# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import TypedDict
from collections.abc import Iterable, Mapping, Sequence


from common.pc98_font import (  # noqa: E402
    REQUIRED_CHARS_FORMAT,
    FontToolError,
    is_cjk,
    requires_mapping,
)


from .sjis import validate_scalar

DEFAULT_TARGET_FIELDS = (
    "translation",
    "target",
    "translated_text",
    "text_zh",
    "zh_cn",
    "zh-CN",
    "zh",
)
DEFAULT_SOURCE_FIELDS = {"source", "source_text", "original"}


class RequiredCharacters(TypedDict):
    format: str
    encoding: str
    selection_policy: str
    characters: list[str]
    sources: dict[str, list[str]]
    summary: dict[str, int]
    inputs: list[str]


class CharacterCollector:
    def __init__(self, encoding: str, policy: str) -> None:
        self.encoding = encoding
        self.policy = policy
        self.characters: list[str] = []
        self.sources: dict[str, list[str]] = {}

    def add(self, text: str, source: str) -> None:
        for ch in text:
            validate_scalar(ch, allowed_controls="\r\n\t")
            if not requires_mapping(ch, self.encoding, self.policy):
                continue
            if ch not in self.sources:
                self.characters.append(ch)
                self.sources[ch] = []
            if source not in self.sources[ch]:
                self.sources[ch].append(source)

    def data(self, inputs: Sequence[str]) -> RequiredCharacters:
        return {
            "format": REQUIRED_CHARS_FORMAT,
            "encoding": self.encoding,
            "selection_policy": self.policy,
            "characters": self.characters,
            "sources": self.sources,
            "summary": {
                "characters": len(self.characters),
                "cjk": sum(is_cjk(ch) for ch in self.characters),
                "other": sum(not is_cjk(ch) for ch in self.characters),
            },
            "inputs": list(inputs),
        }


def _target_fields(args: argparse.Namespace) -> tuple[str, ...]:
    return tuple(args.field) if args.field else DEFAULT_TARGET_FIELDS


def collect_csv(path: Path, collector: CharacterCollector, fields: Sequence[str]) -> None:
    try:
        handle = path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise FontToolError(f"cannot read CSV {path}: {exc}") from exc
    with handle:
        reader = csv.DictReader(handle)
        header = list(reader.fieldnames or [])
        selected = [field for field in fields if field in header]
        if not selected:
            raise FontToolError(
                f"CSV {path} has none of the requested target fields: {', '.join(fields)}"
            )
        for row_number, row in enumerate(reader, start=2):
            identity = row.get("id") or row.get("index") or f"row{row_number}"
            for field in selected:
                value = row.get(field, "") or ""
                if value:
                    collector.add(value, f"{path.name}:{identity}:{field}")


def _collect_json_value(
    value: object,
    collector: CharacterCollector,
    source: str,
    fields: set[str],
    path: str = "$",
    *,
    all_strings: bool = False,
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if key in DEFAULT_SOURCE_FIELDS:
                continue
            if isinstance(child, str) and (all_strings or key in fields):
                collector.add(child, f"{source}:{child_path}")
            else:
                _collect_json_value(
                    child,
                    collector,
                    source,
                    fields,
                    child_path,
                    all_strings=all_strings,
                )
    elif isinstance(value, list):
        for index, child in enumerate(value):
            child_path = f"{path}[{index}]"
            if all_strings and isinstance(child, str):
                collector.add(child, f"{source}:{child_path}")
            else:
                _collect_json_value(
                    child,
                    collector,
                    source,
                    fields,
                    child_path,
                    all_strings=all_strings,
                )


def collect_json(
    path: Path,
    collector: CharacterCollector,
    fields: Sequence[str],
    *,
    all_strings: bool,
) -> None:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise FontToolError(f"cannot read JSON {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise FontToolError(f"invalid JSON in {path}: {exc}") from exc
    _collect_json_value(value, collector, path.name, set(fields), all_strings=all_strings)


def load_required_chars(path: str | Path) -> tuple[list[str], dict[str, str]]:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise FontToolError(f"cannot read required characters {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise FontToolError(f"invalid JSON in required characters {path}: {exc}") from exc
    if not isinstance(data, Mapping) or not isinstance(data.get("characters"), list):
        raise FontToolError("required-character JSON must contain a characters list")
    characters: list[str] = []
    seen: set[str] = set()
    for index, ch in enumerate(data["characters"]):
        if not isinstance(ch, str) or len(ch) != 1:
            raise FontToolError(f"required character {index} is not one scalar")
        if ch in seen:
            continue
        seen.add(ch)
        characters.append(ch)
    targets: dict[str, str] = {}
    raw_targets = data.get("targets", {})
    if raw_targets is not None:
        if not isinstance(raw_targets, Mapping):
            raise FontToolError("required-character targets must be an object")
        for ch, code in raw_targets.items():
            if not isinstance(ch, str) or len(ch) != 1 or not isinstance(code, str):
                raise FontToolError("targets must be one-character keys and hexadecimal strings")
            targets[ch] = code
    return characters, targets


def parse_targets(values: Iterable[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            raise FontToolError(f"target must be CHAR=SJISHEX: {value!r}")
        ch, code = value.split("=", 1)
        if len(ch) != 1:
            raise FontToolError(f"target key must be one character: {ch!r}")
        code = code.strip().upper()
        previous = result.get(ch)
        if previous is not None and previous != code:
            raise FontToolError(f"conflicting explicit targets for {ch!r}")
        result[ch] = code
    return result
