# SPDX-License-Identifier: GPL-2.0-only
"""Plan validated CSV targets and serialize only the active model request."""
from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
import json
from typing import Any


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
            "messages": [{"role": "system", "content": self.system},
                         {"role": "user", "content": self.prefix + self.targets + self.suffix}],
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
    return json.dumps([{k: row[k] for k in ("id", "original_text", "current_draft")} for row in rows], ensure_ascii=False)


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
                targets = group[start:start+self.batch_items]
                yield Prompt(self.system, self.prefix, encode_targets(targets), self.suffix, targets,
                             {"mode": "full"})


def preflight(requests: Iterable[Prompt], limit: int) -> dict[str, int]:
    count = total = peak = 0
    for prompt in requests:
        prompt.check(limit)
        count += 1
        peak = max(peak, prompt.chars)
        total += prompt.chars
    return {"batches": count, "total_input_chars": total, "peak_input_chars": peak,
            "limit": limit, "minimum_remaining_chars": limit-peak}
