# SPDX-License-Identifier: GPL-2.0-only
"""Map event windows and compare user-provided cue evidence without changing the media."""

from __future__ import annotations

import wave
from collections.abc import Sequence
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .errors import require
from .io import sha256_file
from .io import source_path as source_path


def interval_score(left: Sequence[int], right: Sequence[int]) -> float:
    """Transposition-independent change similarity. Never used alone to confirm a cue."""

    def steps(notes: Sequence[int]) -> list[int]:
        require(len(notes) >= 2 and all(type(n) is int and 0 <= n < 128 for n in notes), "invalid pitch evidence")
        return [b - a for a, b in zip(notes[:-1], notes[1:], strict=True)]

    return SequenceMatcher(None, steps(left), steps(right), autojunk=False).ratio()


def cues(events: list[dict[str, Any]], confirmed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def key(row: dict[str, Any]) -> tuple[str, int]:
        return row["stream"], row["offset"]

    choices = {key(c): c for c in confirmed}
    require(len(choices) == len(confirmed), "duplicate scene selection")
    result = []
    for event in events:
        selected = choices.pop(key(event), None)
        source = event["track"]
        decision = "stop" if source is None else "fallback"
        output = source
        if selected is not None:
            require(
                source is not None and bool(selected["evidence"]) and selected["original"] == source,
                "invalid scene binding",
            )
            output = selected["replacement"]
            decision = "silent" if output is None else "substitute"
        result.append({**event, "decision": decision, "output": output})
    require(not choices, "orphan scene selection")
    return result


def verify_clips(root: Path, clips: list[dict[str, Any]]) -> list[dict[str, Any]]:
    verified = []
    for clip in clips:
        f = source_path(root, clip["file"])
        require(sha256_file(f) == clip["sha256"], "recording identity changed")
        with wave.open(str(f), "rb") as wav:
            frames = wav.getnframes()
            require(frames > 0 and wav.getframerate() > 0, "empty recording")
            remaining = frames * wav.getnchannels() * wav.getsampwidth()
            while chunk := wav.readframes(16384):
                remaining -= len(chunk)
            require(remaining == 0, "truncated recording")
            verified.append({"id": clip["id"], "frames": frames, "rate": wav.getframerate(), "sha256": clip["sha256"]})
    return verified


def move_windows(windows: list[dict[str, Any]], maps: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    starts = {}
    ends = {}
    for page, report in maps.items():
        require(
            report["format"] == "pc98-relocation-v1" and report["audit"]["ok"] and page == report["file"],
            "unverified stream",
        )
        for r in report["records"]:
            starts[(page, r["before"])] = r["after"]
            ends[(page, r["before_end"])] = r["after_end"]
    result = []
    for item in windows:
        page = item["page"]
        a, b = (page, item["start"]), (page, item["stop"])
        require(a in starts and b in ends and starts[a] < ends[b], "unmapped or reversed window")
        result.append({**item, "start": starts[a], "stop": ends[b]})
    return result
