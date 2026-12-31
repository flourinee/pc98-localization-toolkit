# SPDX-License-Identifier: GPL-2.0-only
"""Cross-edition candidate review, explicit speaker evidence and whole-clip event playback."""

from __future__ import annotations

import math
import unicodedata
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from difflib import SequenceMatcher
from typing import Any

from .errors import require


def normalize(text: str) -> str:
    return "".join(
        c
        for c in unicodedata.normalize("NFKC", text).casefold()
        if not c.isspace() and not unicodedata.category(c).startswith("P")
    )


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    require(len(a) == len(b) and all(math.isfinite(x) for x in (*a, *b)), "bad speaker features")
    scale = math.hypot(*a) * math.hypot(*b)
    require(scale > 0 and math.isfinite(scale), "invalid speaker norm")
    return sum(x * y for x, y in zip(a, b, strict=True)) / scale


def similarity(a: str, b: str) -> float:
    left, right = normalize(a), normalize(b)
    return SequenceMatcher(None, left, right, autojunk=False).ratio() if left and right else 0.0


def candidates(lines: list[dict[str, Any]], clips: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    """A scene index avoids a Cartesian scan; report disagreement instead of silently binding it."""
    require(limit > 0 and len({c["id"] for c in clips}) == len(clips), "duplicate clip or bad limit")
    by_scene = defaultdict(list)
    by_text = defaultdict(list)
    for i, c in enumerate(clips):
        text = normalize(c["text"])
        if text:
            by_scene[c["scene"]].append(i)
            by_text[text].append(i)
    results = []
    for row in lines:
        text = normalize(row["text"])
        if not text:
            results.append({"id": row["id"], "status": "review", "reason": "no-lexical-text", "candidates": []})
            continue
        matches = []
        for index in sorted(set(by_scene[row["scene"]]) | set(by_text[text])):
            c = clips[index]
            speaker = bool(row.get("speaker")) and row["speaker"] == c.get("speaker")
            same = bool(row["scene"]) and row["scene"] == c["scene"]
            scores = {k: similarity(row[k], c[k]) for k in ("text", "previous", "next") if row.get(k) and c.get(k)}
            if c.get("asr"):
                scores["asr"] = similarity(row["text"], c["asr"])
            if row.get("embedding") and c.get("embedding"):
                scores["speaker_cosine"] = cosine(row["embedding"], c["embedding"])
            matches.append(
                {
                    "clip": c["id"],
                    "same_speaker": speaker,
                    "same_scene": same,
                    "evidence": scores,
                    "rank": (int(speaker and same), scores["text"], sum(scores.values()) / len(scores)),
                }
            )
        matches.sort(key=lambda x: x["rank"], reverse=True)
        results.append({"id": row["id"], "status": "review" if matches else "unmatched", "candidates": matches[:limit]})
    return results


def review(lines: list[dict[str, Any]], clips: list[dict[str, Any]], bindings: list[dict[str, Any]]) -> dict[str, Any]:
    dialogue = {r["id"]: r for r in lines}
    catalog = {r["id"]: r for r in clips}
    require(len(lines) == len(dialogue) and len(clips) == len(catalog), "duplicate input identity")
    windows = []
    covered: set[str] = set()
    used: set[str] = set()
    last: dict[str, int] = {}
    for item in sorted(bindings, key=lambda b: (b["page"], b["start"])):
        page, start, stop = item["page"], item["start"], item["stop"]
        require(last.get(page, 0) <= start < stop, "overlapping trigger or invalid interval")
        last[page] = stop
        row = dialogue[item["line"]]
        ids = item["clips"]
        require(
            isinstance(ids, list) and 1 <= len(ids) <= 2 and bool(item["evidence"]), "missing review or invalid pair"
        )
        for clip_id in ids:
            c = catalog[clip_id]
            require(
                bool(row["speaker"])
                and bool(row["scene"])
                and c["speaker"] == row["speaker"]
                and c["scene"] == row["scene"],
                "speaker/scene conflict",
            )
            require(
                c["sha256"] == item["sources"][clip_id] and len(bytes.fromhex(c["sha256"])) == 32, "changed source clip"
            )
            used.add(clip_id)
        if item["whole"] is True:
            covered.add(item["line"])
        windows.append(item)
    return {
        "format": "pc98-voice-index-v1",
        "windows": windows,
        "messages": len(lines),
        "whole": len(covered),
        "positions": len(windows),
        "pairs": sum(len(w["clips"]) == 2 for w in windows),
        "used": sorted(used),
        "unused": sorted(catalog.keys() - used),
    }


def playback(index: Mapping[str, Any], events: Iterable[dict[str, Any]]) -> list[tuple[str, str]]:
    """A completion must name the active clip. Cancel pending playback on skip, leaving the window or muting."""
    pages: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for window in index["windows"]:
        pages[window["page"]].append(window)
    active = None
    visit: str | int | None = None
    muted = False
    queue: list[str] = []
    actions = []
    for event in events:
        kind = event["kind"]
        require(kind in ("position", "finished", "skip", "mute"), "unknown voice event")
        if "visit_id" in event:
            token = event["visit_id"]
            require(
                kind in ("position", "finished")
                and (type(token) is int or isinstance(token, str) and bool(token.strip())),
                "invalid voice visit ID",
            )
        if kind == "mute":
            muted = event.get("enabled", True)
        if kind == "finished":
            if queue and event["clip"] == queue[0] and event.get("visit_id", visit) == visit:
                queue.pop(0)
                if queue:
                    actions.append(("play", queue[0]))
            continue
        target = None
        if kind == "position" and not muted:
            group = pages[event["page"]]
            i = bisect_right(group, event["offset"], key=lambda w: w["start"]) - 1
            if i >= 0 and event["offset"] < group[i]["stop"]:
                target = group[i]
        # A polling sample alone is not a new entry. Only the producer knows
        # whether the game has returned to the same window between samples.
        if active is target and event.get("visit_id", visit) == visit:
            continue
        visit = event.get("visit_id") if target else None
        if queue:
            actions.append(("stop", queue[0]))
        active = target
        queue = list(target["clips"]) if target else []
        if queue:
            actions.append(("play", queue[0]))
    return actions
