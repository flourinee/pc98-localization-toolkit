# SPDX-License-Identifier: GPL-2.0-only
"""Render decoded events in pixel space. Only the profile defines control semantics."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import product
from math import prod
import re
from typing import Any
import unicodedata

from .static_op_spec import require

SLOTS = re.compile(r"\{([\w.:-]+)\}")
CLOSING = "、。，．？！；：…」』】）》”’！？,.?!"
OPENING = "「『【（《“‘"


@dataclass(frozen=True)
class Window:
    width: int
    height: int
    cell: int = 16
    line: int = 16
    inset: int = 0
    indent: int = 0

    def __post_init__(self) -> None:
        require(
            all(type(v) is int for v in vars(self).values())
            and self.cell >= 2
            and self.line > 0
            and self.height >= self.line
            and min(self.inset, self.indent) >= 0
            and self.width > self.inset + self.indent,
            "invalid window metrics",
        )


def advance(char: str, window: Window, widths: Mapping[str, int]) -> int:
    value = widths.get(char, window.cell if unicodedata.east_asian_width(char) in "FWA" else window.cell // 2)
    require(type(value) is int and value > 0, "invalid glyph width")
    return value


def reflow(text: str, window: Window, widths: Mapping[str, int], samples: Mapping[str, str]) -> str:
    """Keep hard breaks and placeholder groups intact. Reject an indivisible over-wide group."""
    output = []
    for paragraph in text.split("\n"):
        units = re.findall(r"\{[\w.:-]+\}|……|——|.", paragraph)
        lines: list[str] = []
        start = 0
        while start < len(units):
            x = window.inset + (window.indent if start else 0)
            end = start
            while end < len(units):
                rendered = expand(units[end], samples)
                x += sum(advance(c, window, widths) for c in rendered)
                if x > window.width:
                    break
                end += 1
            while start < end < len(units) and (units[end][0] in CLOSING or units[end - 1] in OPENING):
                end -= 1
            require(end > start, "no legal line break in window")
            lines.append("".join(units[start:end]))
            start = end
        output.append("\n".join(lines))
    return "\n".join(output)


def expand(text: str, values: Mapping[str, str]) -> str:
    require(all(k in values for k in SLOTS.findall(text)), "unbound layout variable")
    return SLOTS.sub(lambda m: values[m[1]], text)


def audit_screen(events: Iterable[dict[str, Any]], profile: dict[str, Any], *, limit: int = 4096) -> dict[str, Any]:
    """Run each sample separately; show all offending record IDs and actual ink positions."""
    windows = {k: Window(**v) for k, v in profile["windows"].items()}
    initial = profile["initial"]
    widths = profile.get("widths", {})
    rules = profile.get("controls", {})
    samples = profile.get("samples", {})
    require(
        initial in windows
        and all(isinstance(v, list) and v and all(isinstance(x, str) for x in v) for v in samples.values()),
        "invalid initial window or samples",
    )
    count = prod(len(v) for v in samples.values())
    require(count <= limit, "layout sample limit exceeded")
    trace = list(events)
    issues = []
    screens = []
    for combination in product(*samples.values()):
        values = dict(zip(samples, combination, strict=True))
        current = initial
        positions = {k: (v.inset, 0) for k, v in windows.items()}
        draws: list[dict[str, Any]] = []
        for i, event in enumerate(trace):
            name = event["name"]
            kind = event["kind"]
            action = rules.get(name, kind)
            if action.startswith("window:"):
                current = action[7:]
                require(current in windows, "unknown window")
                continue
            w = windows[current]
            x, y = positions[current]
            if action in ("clear", "page"):
                screens.append({"sample": values, "draws": draws})
                draws = []
                x, y = w.inset, 0
            elif action in ("newline", "wait-line"):
                x, y = w.inset + w.indent, y + w.line
            elif action == "cursor":
                x, y = event["parameters"]["x"], event["parameters"]["y"]
                require(type(x) is int and type(y) is int, "unknown cursor")
            elif action == "text":
                for char in expand(event["text"], values):
                    if char == "\n":
                        x, y = w.inset + w.indent, y + w.line
                        continue
                    width = advance(char, w, widths)
                    if x > w.inset and x + width > w.width:
                        x, y = w.inset + w.indent, y + w.line
                    glyph = dict(window=current, x=x, y=y, char=char, width=width, record_id=event.get("record_id", i))
                    draws.append(glyph)
                    if min(x, y) < 0 or x + width > w.width or y + w.line > w.height:
                        issues.append(dict(glyph, sample=values, problem="overflow"))
                    x += width
            elif action not in ("wait", "noop", "branch", "call", "return"):
                require(False, f"unclassified display event: {name}")
            positions[current] = (x, y)
        screens.append({"sample": values, "draws": draws})
    return {
        "format": "pc98-screen-audit-v1",
        "ok": not issues,
        "samples": count,
        "problems": issues,
        "screens": screens,
    }
