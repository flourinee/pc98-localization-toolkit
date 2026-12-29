# SPDX-License-Identifier: GPL-2.0-only
"""Offline human listening queue. Only metadata, fingerprints and decisions enter the ledger."""

from __future__ import annotations

import hashlib
import json
import wave
from collections import Counter
from pathlib import Path
from typing import Any

from .errors import require
from .io import atomic_json, digest, fingerprint, read_json, sha256_file, source_path
from .voices import review

Row = dict[str, Any]
FORMAT = "pc98-human-listening-v1"


def _index(rows: list[Row]) -> dict[str, Row]:
    result = {item["id"]: item for item in rows}
    require(
        len(result) == len(rows) and all(isinstance(k, str) and k.strip() for k in result), "invalid or duplicate ID"
    )
    return result


def _stamp(path: Path) -> tuple[str, int]:
    """Hash the normalized PCM and its decoding parameters without transmitting samples."""
    with wave.open(str(path), "rb") as src:
        rate, channels, width, frames = src.getframerate(), src.getnchannels(), src.getsampwidth(), src.getnframes()
        h = hashlib.sha256(f"{rate}/{channels}/{width}/{frames}/".encode())
        count = 0
        while raw := src.readframes(16384):
            count += len(raw)
            h.update(raw)
        require(0 < count == frames * width * channels, "empty or truncated WAV")
        return h.hexdigest(), count


def _write(file: Path, data: Row, revision: str | None) -> None:
    payload = {**data, "fingerprint": fingerprint(data)}
    atomic_json(file, payload, expected=revision, overwrite=revision is not None)


def _load(file: Path) -> tuple[Row, str]:
    raw = file.read_bytes()
    data = json.loads(raw)
    expected = data.pop("fingerprint")
    require(data["format"] == FORMAT and expected == fingerprint(data), "changed listening ledger")
    return data, digest(raw)


def _label(value: str) -> bool:
    return isinstance(value, str) and bool(value.strip())


class HumanReview:
    def __init__(self, plan: Path):
        config = read_json(plan)
        self.root = plan.parent / config["root"]
        self.lines = _index(read_json(plan.parent / config["lines"]))
        self.clips = _index(read_json(plan.parent / config["clips"]))
        self.jobs = _index(read_json(plan.parent / config["proposals"]))
        self.edition = config["edition"]
        require(_label(self.edition), "edition is required")
        self.limits = {"clips": 12, "bytes": 5 << 20, "session_bytes": 32 << 20}
        overrides = config.get("limits", {})
        require(
            overrides.keys() <= self.limits.keys() and all(type(v) is int and v > 0 for v in overrides.values()),
            "bad limits",
        )
        self.limits.update(overrides)
        self.keys = {}
        for key, job in self.jobs.items():
            ids = job["clips"]
            require(
                isinstance(ids, list)
                and 1 <= len(ids) <= 2
                and type(job["whole"]) is bool
                and 0 <= job["start"] < job["stop"],
                "invalid proposal",
            )
            self.keys[key] = fingerprint([self.edition, job, self.lines[job["line"]], [self.clips[i] for i in ids]])
        self.identity = fingerprint([self.keys, self.limits])

    def _evidence(self, key: str) -> Row:
        items = []
        for clip_id in self.jobs[key]["clips"]:
            clip = self.clips[clip_id]
            path = source_path(self.root, clip["file"])
            require(sha256_file(path) == clip["sha256"], "changed recording")
            pcm, size = _stamp(path)
            items.append(
                {
                    "id": clip_id,
                    "file": clip["file"],
                    "sha256": clip["sha256"],
                    "pcm": pcm,
                    "pcm_bytes": size,
                    "file_bytes": path.stat().st_size,
                }
            )
        return {
            "id": key,
            "identity": self.keys[key],
            "line": self.jobs[key]["line"],
            "audio_key": fingerprint([i["pcm"] for i in items]),
            "recordings": items,
        }

    def _current(self, file: Path) -> tuple[Row, str]:
        data, revision = _load(file)
        require(data["plan"] == self.identity, "changed review inputs; initialize a new ledger with --previous")
        return data, revision

    def start(self, file: Path, previous: Path | None = None) -> Row:
        data: Row = {
            "format": FORMAT,
            "plan": self.identity,
            "decisions": {},
            "listened": {},
            "usage": {},
            "active": None,
            "receipts": {},
            "sequence": 0,
        }
        if previous is not None:
            old, _ = _load(previous)
            require(old["active"] is None, "finish or abandon the open batch first")
            for name in ("usage", "listened"):
                data[name] = old[name]
            for key, value in old["decisions"].items():
                if self.keys.get(key) == value["identity"]:
                    require(self._evidence(key)["audio_key"] == value["audio_key"], "changed PCM")
                    data["decisions"][key] = value
        _write(file, data, None)
        return self.status(file)

    def status(self, file: Path) -> Row:
        state, _ = self._current(file)
        decisions = state["decisions"]
        return {
            "reviewer_type": "human",
            "total": len(self.jobs),
            "pending": len(self.jobs) - len(decisions),
            "counts": dict(Counter(d["decision"] for d in decisions.values())),
            "active": state["active"]["batch"] if state["active"] else None,
        }

    def claim(self, file: Path, session: str) -> Row:
        require(_label(session), "name the human review session")
        state, revision = self._current(file)
        if state["active"]:
            batch: Row = state["active"]
            require(batch["session"] == session, "another batch is active")
            return batch
        charged = state["usage"].get(session, 0)
        total = clips = pcm = 0
        jobs = []
        for key in self.jobs:
            if key in state["decisions"]:
                continue
            entry = self._evidence(key)
            media = entry["recordings"]
            size = sum(r["file_bytes"] for r in media)
            samples = sum(r["pcm_bytes"] for r in media)
            cost = max(size, samples)
            require(cost <= self.limits["bytes"] and len(media) <= self.limits["clips"], "proposal exceeds one batch")
            if (
                total + cost > self.limits["bytes"]
                or clips + len(media) > self.limits["clips"]
                or charged + total + cost > self.limits["session_bytes"]
            ):
                break
            entry["prior_listening"] = state["listened"].get(entry["audio_key"])
            total += cost
            clips += len(media)
            pcm += samples
            jobs.append(entry)
        require(bool(jobs), "nothing pending or session budget exhausted")
        state["sequence"] += 1
        batch = {
            "batch": fingerprint([revision, session, state["sequence"], jobs]),
            "session": session,
            "jobs": jobs,
            "reviewer_type": "human",
            "pcm_bytes": pcm,
            "reserved_bytes": total,
            "clips": clips,
        }
        state["usage"][session] = charged + total
        state["active"] = batch
        _write(file, state, revision)
        return batch

    def abandon(self, file: Path, batch: str) -> None:
        state, revision = self._current(file)
        require(state["active"] is not None and state["active"]["batch"] == batch, "unknown open batch")
        state["active"] = None
        _write(file, state, revision)

    def record(self, file: Path, answers: Row) -> Row:
        state, revision = self._current(file)
        batch = answers["batch"]
        proof = fingerprint(answers)
        if batch in state["receipts"]:
            require(state["receipts"][batch] == proof, "conflicting replay")
            return self.status(file)
        current = state["active"]
        require(current is not None and batch == current["batch"], "not the active batch")
        require(
            answers.get("reviewer_type") == "human" and _label(answers["reviewer"]), "explicit human review required"
        )
        records = _index(answers["decisions"])
        require(records.keys() == {item["id"] for item in current["jobs"]}, "complete the entire claimed batch")
        for key, row in records.items():
            evidence = self._evidence(key)
            decision = row["decision"]
            require(decision in ("approve", "reject", "uncertain") and _label(row["note"]), "invalid human decision")
            heard = row["listened"]
            require(type(heard) is bool, "listened must be explicit")
            sound = evidence["audio_key"]
            if heard:
                state["listened"][sound] = {"reviewer": answers["reviewer"], "note": row["note"], "batch": batch}
            elif decision == "approve":
                require(sound in state["listened"] and row.get("reuse") == sound, "missing listening evidence")
            state["decisions"][key] = {
                "identity": self.keys[key],
                "audio_key": sound,
                "reviewer": answers["reviewer"],
                "note": row["note"],
                "decision": decision,
                "listened": heard,
                "batch": batch,
            }
        state["active"] = None
        state["receipts"][batch] = proof
        _write(file, state, revision)
        return self.status(file)

    def reopen(self, file: Path, key: str) -> None:
        state, revision = self._current(file)
        require(state["active"] is None and key in state["decisions"], "unknown decision or active batch")
        previous = state["decisions"].pop(key)
        state.setdefault("history", []).append({"id": key, **previous})
        _write(file, state, revision)

    def approved(self, file: Path) -> list[Row]:
        state, _ = self._current(file)
        results = []
        for key, decision in state["decisions"].items():
            if decision["decision"] != "approve":
                continue
            record = self._evidence(key)
            require(
                record["audio_key"] == decision["audio_key"] and decision["identity"] == self.keys[key],
                "stale human review",
            )
            sources = {r["id"]: r["sha256"] for r in record["recordings"]}
            results.append(
                {
                    **self.jobs[key],
                    "sources": sources,
                    "evidence": {"human": decision, "listening": state["listened"][record["audio_key"]]},
                }
            )
        review(list(self.lines.values()), list(self.clips.values()), results)
        return results
