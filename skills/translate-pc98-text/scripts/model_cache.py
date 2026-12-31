# SPDX-License-Identifier: GPL-2.0-only
"""Project-local, request-bound receipts. CSV order is never a cache identity."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from pc98_toolkit.io import digest, fingerprint, json_bytes, publish_directory, read_json, sha256_file


class RequestCache:
    """Keep one numbered slot per ordered target group, including interrupted runs."""

    def __init__(self, out: Path, namespace: dict[str, Any], legacy: list[dict[str, Any]]):
        self.out = out
        self.policy = fingerprint(namespace)
        self.slots: dict[tuple[str, ...], tuple[int, dict[str, Any]]] = {}
        self.last = 0
        for index, old in enumerate(legacy, 1):
            self.slots[tuple(old["ids"])] = (index, old)
            self.last = index
        for path in sorted(out.glob("cache-*.json")):
            digits = path.stem.removeprefix("cache-")
            if not digits.isascii() or not digits.isdigit():
                continue
            slot = int(digits)
            self.last = max(self.last, slot)
            try:
                record = read_json(path)
            except ValueError:
                continue
            if (
                isinstance(record, dict)
                and record.get("format") == "pc98-request-cache-v1"
                and isinstance(record.get("ids"), list)
                and all(isinstance(x, str) for x in record["ids"])
            ):
                self.slots[tuple(record["ids"])] = (slot, record)

    def lookup(self, ids: list[str], request: bytes, evidence: dict[str, Any]) -> tuple[dict[str, Any], bytes | None]:
        old: dict[str, Any]
        previous = self.slots.get(tuple(ids))
        if previous is None:
            self.last += 1
            slot, old = self.last, {}
        else:
            slot, old = previous
        identity = {
            "format": "pc98-request-cache-v1",
            "ids": ids,
            "policy": self.policy,
            "request_sha256": digest(request),
            "context_sha256": fingerprint(evidence),
        }
        receipt = {**identity, "slot": slot}
        request_path = self.out / f"request-{slot:04}.json"
        response_path = self.out / f"response-{slot:04}.json"
        if old.get("format") == identity["format"]:
            matches = all(old.get(k) == v for k, v in identity.items())
        else:
            # Legacy receipts have already passed batch, full-context and endpoint checks.
            matches = old.get("request_sha256") == identity["request_sha256"]
        if (
            matches
            and request_path.is_file()
            and response_path.is_file()
            and sha256_file(request_path) == identity["request_sha256"]
        ):
            raw = response_path.read_bytes()
            if digest(raw) == old.get("response_sha256"):
                return receipt, raw
        return receipt, None

    def save(self, receipt: dict[str, Any], request: bytes, response: bytes) -> None:
        number = f"{receipt['slot']:04}"
        with tempfile.TemporaryDirectory(dir=self.out.parent) as temp:
            stage = Path(temp) / "items"
            stage.mkdir()
            (stage / f"request-{number}.json").write_bytes(request)
            (stage / f"response-{number}.json").write_bytes(response)
            (stage / f"cache-{number}.json").write_bytes(json_bytes(receipt))
            publish_directory(stage, self.out, replace=True)
