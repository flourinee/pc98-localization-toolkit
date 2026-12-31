# SPDX-License-Identifier: GPL-2.0-only
"""Bounded NUL-string candidates; never a source-coverage or translation approval."""

from __future__ import annotations

import codecs
from typing import Any

from ne_format import NEError, sha


def _text_character(char):
    # U+3000 is whitespace but Python's isprintable() returns False for it.
    return char.isprintable() or char.isspace()


def _suffix(raw, encoding):
    """Find a strictly decodable printable suffix in linear time, keeping byte positions."""
    try:
        text = raw.decode(encoding, "strict")
        if all(_text_character(c) for c in text):
            return 0, text, None
    except UnicodeError:
        pass
    decoder = codecs.getincrementaldecoder(encoding)(errors="strict")
    start: int | None = None
    parts: list[str] = []
    unit_start, reason = 0, "nontext-or-invalid-prefix"
    for pos, byte in enumerate(raw):
        try:
            piece = decoder.decode(bytes([byte]), final=False)
        except UnicodeError:
            decoder.reset()
            start, parts = None, []
            # The current byte can be the start of a new unit after a bad lead byte.
            if unit_start == pos:
                unit_start = pos + 1
                continue
            unit_start = pos
            try:
                piece = decoder.decode(bytes([byte]), final=False)
            except UnicodeError:
                decoder.reset()
                unit_start = pos + 1
                continue
        if not piece:
            continue
        if all(_text_character(c) for c in piece):
            if start is None:
                start = unit_start
            parts.append(piece)
        else:
            start, parts = None, []
        unit_start = pos + 1
    try:
        tail = decoder.decode(b"", final=True)
    except UnicodeError:
        return None, "", "incomplete-or-invalid-final-unit"
    if tail:
        return None, "", "stateful-decoder-tail-needs-adapter"
    if start is None:
        return None, "", "no-decodable-printable-suffix"
    text = "".join(parts)
    if raw[start:].decode(encoding, "strict") != text:
        return None, "", "ambiguous-decoder-boundary"
    return start, text, reason


def _scan_region(image, region, regions, encoding, codec_name, min_chars, max_candidates, rows, skipped):
    start, end = region["file_offset"], region["file_offset"] + region["bytes"]
    aliases = [
        r["id"]
        for r in regions
        if r is not region and max(start, r["file_offset"]) < min(end, r["file_offset"] + r["bytes"])
    ]
    region["overlaps"] = aliases
    region["candidate_count"] = 0
    region["findings"] = {}
    region["finding_examples"] = []

    def finding(reason, at, size):
        entry = region["findings"].setdefault(reason, {"count": 0, "bytes": 0})
        entry["count"] += 1
        entry["bytes"] += size
        if len(region["finding_examples"]) < 20:
            region["finding_examples"].append({"reason": reason, "file_offset": at, "bytes": size})

    complete = True
    pos = start
    while pos < end:
        if len(rows) >= max_candidates:
            finding("candidate-limit-unprocessed", pos, end - pos)
            skipped.append(
                {"region": region["id"], "file_offset": pos, "bytes": end - pos, "reason": "candidate-limit"}
            )
            complete = False
            break
        nul = image.data.find(b"\0", pos, end)
        if nul < 0:
            finding("unterminated-region-tail", pos, end - pos)
            break
        raw = image.data[pos:nul]
        if raw:
            suffix, text, reason = _suffix(raw, encoding)
            if suffix is None:
                finding(reason, pos, len(raw))
            elif len(text) < min_chars or not text.strip():
                finding("below-threshold-or-whitespace-only", pos, len(raw))
            else:
                at = pos + suffix
                source = image.data[at:nul]
                if suffix:
                    finding("unclassified-prefix", pos, suffix)
                ambiguity = ["start-boundary-unverified"]
                if reason:
                    ambiguity.append(reason)
                if aliases:
                    ambiguity.append("overlapping-regions")
                if region["kind"] == "code-segment":
                    ambiguity.append("code-bytes-can-resemble-text")
                if region["kind"] == "resource":
                    ambiguity.append("resource-template-not-decoded")
                rows.append(
                    {
                        "id": f"{region['id']}:cstring-{at - start:08x}",
                        "region_id": region["id"],
                        "file_offset": at,
                        "region_offset": at - start,
                        "bytes": len(source),
                        "terminator_file_offset": nul,
                        "raw_hex": source.hex(),
                        "source_sha256": sha(source),
                        "original_text": text,
                        "source_encoding": codec_name,
                        "ambiguities": ambiguity,
                    }
                )
                region["candidate_count"] += 1
        pos = nul + 1
    region["finding_examples_omitted"] = max(
        0, sum(x["count"] for x in region["findings"].values()) - len(region["finding_examples"])
    )
    return complete


def scan_native_strings(image, encoding, min_chars=2, max_candidates=100000):
    if not image.windows:
        raise NEError("native string scan requires a Windows NE target")
    if not encoding:
        raise NEError("source encoding must be explicitly selected")
    codec = codecs.lookup(encoding)
    if (
        codec.name.startswith(("iso2022", "hz", "utf-7"))
        or "A".encode(encoding) != b"A"
        or "\0".encode(encoding) != b"\0"
    ):
        raise NEError(
            "scan requires an ASCII-compatible stateless encoding with single-byte NUL; use a project adapter"
        )
    if not 1 <= min_chars <= 4096:
        raise NEError("min_chars outside 1..4096")
    if not 1 <= max_candidates <= 1000000:
        raise NEError("max_candidates outside 1..1000000")
    regions: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for s in image.segments:
        region = {
            "id": f"segment-{s['segment']}",
            "segment": s["segment"],
            "kind": "data-segment" if s["flags"] & 1 else "code-segment",
            "file_offset": s["file_offset"],
            "bytes": s["declared_bytes"],
        }
        if s["file_offset"] is None or s["iterated"]:
            skipped.append({**region, "reason": "unbacked-segment" if s["file_offset"] is None else "iterated-segment"})
        else:
            regions.append(region)
    for r in image.resources:
        regions.append(
            {
                "id": r["key"],
                "kind": "resource",
                "resource_type": r["type"],
                "resource_id": r["id"],
                "file_offset": r["file_offset"],
                "bytes": r["bytes"],
            }
        )
    complete = not any(r["reason"] == "iterated-segment" for r in skipped)
    for region in regions:
        if not _scan_region(image, region, regions, encoding, codec.name, min_chars, max_candidates, rows, skipped):
            complete = False
    intervals = sorted((r["file_offset"], r["file_offset"] + r["bytes"]) for r in regions)
    gaps, cursor = [], 0
    for a, b in intervals:
        if cursor < a:
            gaps.append(
                {"file_offset": cursor, "bytes": a - cursor, "reason": "outside-scanned-segments-and-resources"}
            )
        cursor = max(cursor, b)
    if cursor < len(image.data):
        gaps.append(
            {
                "file_offset": cursor,
                "bytes": len(image.data) - cursor,
                "reason": "outside-scanned-segments-and-resources",
            }
        )
    return {
        "format": "pc98-ne-native-string-candidates-v1",
        "source_sha256": sha(image.data),
        "source_bytes": len(image.data),
        "source_encoding": codec.name,
        "min_chars": min_chars,
        "max_candidates": max_candidates,
        "rows": rows,
        "regions": regions,
        "skipped_regions": skipped,
        "unscanned_file_ranges": gaps,
        "scan_completed": complete,
        "candidate_count": len(rows),
    }
