# SPDX-License-Identifier: GPL-2.0-only
"""Plan validated CSV targets and serialize only the active model request."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from csv_context import NOTES, ReadingIndex
from pc98_toolkit.io import fingerprint
from terminology import scope_matches


def controls_for_model(controls: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    keys = ("file", "id", "offset", "name", "visible_output", "rendered_text")
    return [{k: row[k] for k in keys if k in row} for row in controls]


@dataclass(frozen=True)
class Prompt:
    system: str
    prefix: str
    targets: str
    suffix: str
    rows: list[dict[str, Any]]
    evidence: dict[str, Any]

    @property
    def chars(self) -> int:
        return len(self.system) + len(self.prefix) + len(self.targets) + len(self.suffix)

    def payload(self, model: str | None, temperature: float, max_tokens: int, json_mode: bool) -> dict[str, Any]:
        result: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": self.system},
                {"role": "user", "content": self.prefix + self.targets + self.suffix},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if json_mode:
            result["response_format"] = {"type": "json_object"}
        return result

    def check(self, limit: int) -> None:
        if self.chars > limit:
            raise ValueError(
                f"{self.evidence['mode']} text exceeds local_max_input_chars for {self.rows[0]['id']}: "
                f"{self.chars} > {limit} (system={len(self.system)}, context={len(self.prefix)}, "
                f"targets={len(self.targets)}, controls={len(self.suffix)}); no request sent"
            )


def encode_targets(rows: list[dict[str, Any]]) -> str:
    return json.dumps(
        [{k: row[k] for k in ("id", "original_text", "current_draft")} for row in rows], ensure_ascii=False
    )


class FullRequests:
    """Cache one immutable JSON frame. Preserve the 0.4 full request byte order."""

    def __init__(self, rows, context, plain, system, common, batch_items):
        self.system = system
        self.batch_items = batch_items
        self.groups: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            self.groups.setdefault(row["scene"] or "file:" + row["file"], []).append(row)
        frame = {**common, "full_text": plain, "terminology": context["terminology"], "context": context["context"]}
        self.prefix = json.dumps(frame, ensure_ascii=False)[:-1] + ', "targets": '
        controls = controls_for_model(context["controls"])
        self.suffix = (', "controls": ' + json.dumps(controls, ensure_ascii=False) if controls else "") + "}"

    def __iter__(self) -> Iterator[Prompt]:
        for group in self.groups.values():
            for start in range(0, len(group), self.batch_items):
                targets = group[start : start + self.batch_items]
                yield Prompt(self.system, self.prefix, encode_targets(targets), self.suffix, targets, {"mode": "full"})


def preflight(requests: Iterable[Prompt], limit: int) -> dict[str, int]:
    count = total = peak = 0
    for prompt in requests:
        prompt.check(limit)
        count += 1
        peak = max(peak, prompt.chars)
        total += prompt.chars
    return {
        "batches": count,
        "total_input_chars": total,
        "peak_input_chars": peak,
        "limit": limit,
        "minimum_remaining_chars": limit - peak,
    }


def applicable(terms, rows):
    """Keep all applicable alternatives, including per-record exceptions and competing translations."""

    def relevant(term):
        aliases = [term["source"], *term.get("aliases", [])]
        for row in rows:
            if scope_matches(term, row) and (
                any(s in row["original_text"] for s in aliases)
                or row["id"] in term.get("scope", {}).get("ids", [])
                or any(row["id"] == e["id"] for e in term.get("exceptions", []))
            ):
                return True
        return False

    return {**terms, "terms": [t for t in terms["terms"] if relevant(t)]}


def adjacent_controls(manifest):
    """Bind the original runs on both sides of each text, without crossing files."""
    bindings = {}
    for file in manifest["files"]:
        prior = None
        controls: list[dict[str, Any]] = []
        for record in file["records"]:
            if record["kind"] == "text":
                prior = record["id"]
                bindings[prior] = controls
                controls = []
            elif record["kind"] == "control":
                control = {"file": file["file"], **record}
                controls.append(control)
                if prior is not None:
                    bindings[prior].append(control)
    return bindings


def compact_row(plain, source):
    # Keep the effective wording whenever it differs. Never re-inject raw_hex or
    # source_fields, which can include structural bytes or unrelated data.
    result = {k: plain[k] for k in ("id", "scene", "file", "original_text", "speaker", "scope", "metadata")}
    result.update({k: source["source_fields"][k] for k in (*NOTES, "name_form") if k in source["source_fields"]})
    for key in ("translation_draft", "translation_second", "translation_final", "effective_text", "reviewed_text"):
        if plain[key] and plain[key] != plain["original_text"]:
            result[key] = plain[key]
    return result


class SelectedRequests:
    """One source-order pass to index CSV targets, then a bounded read per request."""

    def __init__(self, rows, context, plain, system, common, batch_items, limit, mode, before, after):
        self.mode, self.before, self.after, self.limit = mode, before, after, limit
        self.system = system
        self.context = context
        self.common = common
        self.batch_items = batch_items
        self.controls = adjacent_controls(context["source_manifest"])
        self.index = ReadingIndex(context["full_text"], context["context"].get("edges", []))
        self.plain = {r["id"]: compact_row(r, self.index.rows[r["id"]]) for r in plain}
        # The CSV can be reordered, and the gap file need not contain the neighbors.
        pending = {r["id"]: r for r in rows}
        self.units: dict[tuple[int, bool, str], list[dict[str, Any]]] = {}
        for identifier in self.index.rows:
            if identifier in pending:
                unit = self.index.units[identifier]
                self.units.setdefault(unit, []).append(pending[identifier])

    def prompt(self, units, before, after):
        targets = [row for unit in units for row in unit]
        local, linked, edges = self.index.select([r["id"] for r in targets], self.mode, before, after)
        keys = local + linked
        originals = [self.index.rows[k] for k in keys]
        rows = [self.plain[k] for k in keys]
        evidence = {
            "mode": self.mode,
            "local_ids": local,
            "linked_ids": linked,
            "source_sha256": fingerprint(originals),
            "window_before": before,
            "window_after": after,
            "unresolved_edges": [e for e in edges if e.get("confirmed") is not True],
            "unknown_speakers": [r["id"] for r in rows if not r.get("speaker")],
        }
        extra = {**self.context["context"], "edges": edges}
        if isinstance(extra.get("character_bible"), dict):
            people = {r.get(k) or r.get("metadata", {}).get(k) for r in rows for k in ("speaker", "addressee")}
            extra["character_bible"] = {k: v for k, v in extra["character_bible"].items() if k in people}
        controls = {c["id"]: c for k in keys for c in self.controls[k]}
        evidence["control_sha256"] = fingerprint(list(controls.values()))
        content = {
            **self.common,
            "context_mode": self.mode,
            "context_rows": [self.plain[k] for k in local],
            "linked_rows": [self.plain[k] for k in linked],
            "terminology": applicable(self.context["terminology"], originals),
            "context": extra,
            "controls": controls_for_model(list(controls.values())),
        }
        prefix = json.dumps(content, ensure_ascii=False)[:-1] + ', "targets": '
        return Prompt(self.system, prefix, encode_targets(targets), "}", targets, evidence)

    def bounded(self, units: list[list[dict[str, Any]]]) -> Iterator[Prompt]:
        before, after = self.before, self.after
        while True:
            candidate = self.prompt(units, before, after)
            if candidate.chars <= self.limit:
                yield candidate
                return
            if self.mode == "window" and (before or after):
                before, after = before // 2, after // 2
                continue
            if len(units) == 1:
                candidate.check(self.limit)
            del candidate
            middle = len(units) // 2
            yield from self.bounded(units[:middle])
            yield from self.bounded(units[middle:])
            return

    def __iter__(self) -> Iterator[Prompt]:
        previous = None
        chunk: list[list[dict[str, Any]]] = []
        count = 0
        for (path, _, _), unit in self.units.items():
            if len(unit) > self.batch_items:
                raise ValueError(f"semantic group exceeds batch size at {unit[0]['id']}")
            if count and (path != previous or count + len(unit) > self.batch_items):
                yield from self.bounded(chunk)
                chunk, count = [], 0
            previous = path
            chunk.append(unit)
            count += len(unit)
        if chunk:
            yield from self.bounded(chunk)
