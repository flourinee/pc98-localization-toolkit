# SPDX-License-Identifier: GPL-2.0-only
"""Render decoded events in pixel space. Only the profile defines control semantics."""

from __future__ import annotations

import codecs
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from math import prod
from typing import Any

from .errors import require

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
    encoding: str | None = None

    def __post_init__(self) -> None:
        require(
            all(type(v) is int for k, v in vars(self).items() if k != "encoding")
            and self.cell >= 2
            and self.line > 0
            and self.height >= self.line
            and min(self.inset, self.indent) >= 0
            and self.width > self.inset + self.indent,
            "invalid window metrics",
        )

        if self.encoding is not None:
            require(isinstance(self.encoding, str), "invalid window encoding")
            try:
                codecs.lookup(self.encoding)
            except LookupError as exc:
                raise ValueError("unknown window encoding") from exc

    @property
    def continuation(self) -> int:
        return self.inset + self.indent


def advance(char: str, window: Window, widths: Mapping[str, int]) -> int:
    if char in widths:
        value = widths[char]
        require(type(value) is int and value > 0, "invalid glyph width")
        return value
    if window.encoding is not None:
        size = len(char.encode(window.encoding))
        require(size in (1, 2), "expected a single- or double-byte glyph")
        return window.cell if size == 2 else window.cell // 2
    return window.cell if unicodedata.east_asian_width(char) in "FWA" else window.cell // 2


def inline_pattern(controls: Sequence[str]) -> str:
    require(
        isinstance(controls, (list, tuple))
        and all(isinstance(c, str) and c and "\r" not in c and "\n" not in c for c in controls),
        "invalid inline controls",
    )
    return "|".join(map(re.escape, sorted(controls, key=len, reverse=True))) or r"(?!)"


def reflow(
    text: str,
    window: Window,
    widths: Mapping[str, int],
    samples: Mapping[str, str],
    *,
    inline_controls: Sequence[str] = (),
) -> str:
    """Keep original hard breaks and attach zero-width controls to the preceding glyph."""
    token = re.compile(rf"({inline_pattern(inline_controls)})|{SLOTS.pattern}|……|——|.")
    output: list[str] = []
    for i, paragraph in enumerate(re.split(r"(\r\n?|\n)", text)):
        if i % 2:
            output.append(paragraph)
            continue
        units: list[str] = []
        lengths = []
        glyphs = []
        prefix = ""
        for match in token.finditer(paragraph):
            if match[1]:
                if units:
                    units[-1] += match[0]
                else:
                    prefix += match[0]
                continue
            units.append(prefix + match[0])
            prefix = ""
            glyphs.append(match[0])
            lengths.append(sum(advance(c, window, widths) for c in expand(match[0], samples)))
        output.append(prefix)
        start = 0
        while start < len(units):
            x = window.continuation if i or start else window.inset
            end = start
            while end < len(units) and x + lengths[end] <= window.width:
                x += lengths[end]
                end += 1
            while start < end < len(units) and (glyphs[end][0] in CLOSING or glyphs[end - 1] in OPENING):
                end -= 1
            require(end > start, "no legal line break in window")
            if start:
                output.append("\n")
            output.extend(units[start:end])
            start = end
    return "".join(output)


def expand(text: str, values: Mapping[str, str]) -> str:
    require(all(k in values for k in SLOTS.findall(text)), "unbound layout variable")
    return SLOTS.sub(lambda m: values[m[1]], text)


def audit_screen(events: Iterable[dict[str, Any]], profile: dict[str, Any], *, limit: int = 4096) -> dict[str, Any]:
    """Run each sample separately; show all offending record IDs and actual ink positions."""
    windows = {k: Window(**v) for k, v in profile["windows"].items()}
    initial = profile["initial"]
    widths = profile.get("widths", {})
    inline = re.compile(inline_pattern(profile.get("inline_controls", ())))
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
                x, y = w.continuation, y + w.line
            elif action == "cursor":
                x, y = event["parameters"]["x"], event["parameters"]["y"]
                require(type(x) is int and type(y) is int, "unknown cursor")
            elif action == "text":
                body = expand(inline.sub("", event["text"]), values)
                for char in body.replace("\r\n", "\n").replace("\r", "\n"):
                    if char == "\n":
                        x, y = w.continuation, y + w.line
                        continue
                    width = advance(char, w, widths)
                    if x > w.inset and x + width > w.width:
                        x, y = w.continuation, y + w.line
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
