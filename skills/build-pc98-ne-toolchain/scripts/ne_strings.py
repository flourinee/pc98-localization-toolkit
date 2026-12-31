# SPDX-License-Identifier: GPL-2.0-only
"""Windows NE RT_STRING source views and rebuilds."""

from __future__ import annotations

import codecs
import json
import struct
from typing import Any

from ne_image import NEError, NEImage, sha, span


def string_block(payload: bytes) -> tuple[list[bytes], int]:
    strings, pos = [], 0
    for _ in range(16):
        n = span(payload, pos, 1)[0]
        pos += 1
        strings.append(span(payload, pos, n))
        pos += n
    return strings, pos


def _source_rows(image: NEImage, encoding: str) -> list[dict[str, Any]]:
    if not image.windows:
        raise NEError("Windows RT_STRING requires target OS 2 or 4")
    if not encoding:
        raise NEError("source encoding must be explicitly selected")
    codecs.lookup(encoding)
    rows = []
    for r in image.resources:
        if r["type"] != 6:
            continue
        if isinstance(r["id"], int) and not 1 <= r["id"] <= 4096:
            raise NEError("STRINGTABLE block ID outside 16-bit string-ID domain")
        strings, _ = string_block(image.payload(r))
        for slot, raw in enumerate(strings):
            rows.append(
                {
                    "id": f"{r['key']}:slot-{slot:02d}",
                    "resource_key": r["key"],
                    "slot": slot,
                    "string_id": (r["id"] - 1) * 16 + slot if isinstance(r["id"], int) else None,
                    "raw_hex": raw.hex(),
                    "source_sha256": sha(raw),
                    "original_text": raw.decode(encoding, "strict"),
                    "translation": None,
                    "clear": False,
                }
            )
    return rows


def export_strings(image: NEImage, encoding: str) -> dict[str, Any]:
    rows = _source_rows(image, encoding)
    result = {
        "format": "pc98-ne-strings-v1",
        "source_sha256": image.identity["sha256"],
        "source_bytes": len(image.data),
        "source_encoding": encoding,
        "rows": rows,
    }
    result["source_view_sha256"] = sha(
        json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    return result


def _collect_string_edits(
    supplied: list[Any], expected: dict[str, dict[str, Any]], target_encoding: str
) -> dict[str, dict[int, bytes]]:
    edits: dict[str, dict[int, bytes]] = {}
    seen: set[str] = set()
    for row in supplied:
        if not isinstance(row, dict) or row.get("id") not in expected or row["id"] in seen:
            raise NEError("unknown/duplicate string row")
        rid = row["id"]
        seen.add(rid)
        base = expected[rid]
        for key in ("resource_key", "slot", "string_id", "raw_hex", "source_sha256", "original_text"):
            if row.get(key) != base[key]:
                raise NEError(f"changed immutable source field: {rid}/{key}")
        value = row.get("translation")
        clear = row.get("clear", False)
        if not isinstance(clear, bool) or (value is not None and not isinstance(value, str)):
            raise NEError("translation must be text/null; clear must be boolean")
        if clear and value not in ("", None):
            raise NEError("clear conflicts with a nonempty translation")
        if clear:
            encoded = b""
        elif value in ("", None):
            encoded = bytes.fromhex(base["raw_hex"])
        else:
            encoded = value.encode(target_encoding, "strict")
        if len(encoded) > 255:
            raise NEError(f"encoded string exceeds 255 bytes: {rid}")
        if encoded != bytes.fromhex(base["raw_hex"]):
            edits.setdefault(base["resource_key"], {})[base["slot"]] = encoded
    return edits


def rebuild_strings(
    image: NEImage, manifest: dict[str, Any], target_encoding: str | None = None, allocation: str = "in-place"
) -> tuple[bytes, dict[str, Any]]:
    if not isinstance(manifest, dict) or manifest.get("format") != "pc98-ne-strings-v1":
        raise NEError("unsupported string manifest")
    if manifest.get("source_sha256") != image.identity["sha256"] or manifest.get("source_bytes") != len(image.data):
        raise NEError("source file identity mismatch")
    if not isinstance(manifest.get("source_encoding"), str):
        raise NEError("expected string source_encoding")
    rows = _source_rows(image, manifest["source_encoding"])
    expected = {r["id"]: r for r in rows}
    source = {key: manifest.get(key) for key in ("format", "source_sha256", "source_bytes", "source_encoding")}
    source["rows"] = rows
    if manifest.get("source_view_sha256") != sha(
        json.dumps(source, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ):
        raise NEError("source encoding/view fingerprint changed; re-export from the original")
    supplied = manifest.get("rows")
    if not isinstance(supplied, list) or len(supplied) != len(expected):
        raise NEError("complete string row set is required")
    resolved_encoding = target_encoding or manifest["source_encoding"]
    codecs.lookup(resolved_encoding)
    edits = _collect_string_edits(supplied, expected, resolved_encoding)
    if allocation not in ("in-place", "append"):
        raise NEError("unknown allocation policy")
    if not edits:
        return image.data, {"ok": True, "no_edit_identity": True, "changed_resources": [], "growth": 0}
    if image.header["checksum"]:
        raise NEError("nonzero NE checksum requires a verified checksum adapter")
    if any(s["iterated"] for s in image.segments):
        raise NEError("iterated segment extents require a project adapter before rebuilding")
    result = bytearray(image.data)
    changes = []
    unit = 1 << image.resource_shift
    for resource in image.resources:
        key = resource["key"]
        if key not in edits:
            continue
        if resource["overlapping_resources"]:
            raise NEError("editing aliased/overlapping resources requires a project adapter")
        start, size = resource["file_offset"], resource["bytes"]
        if any(max(start, a) < min(start + size, b) for a, b in image.protected):
            raise NEError("resource overlaps segment, fixups or executable metadata")
        old = image.payload(resource)
        strings, parsed = string_block(old)
        for slot, encoded in edits[key].items():
            strings[slot] = encoded
        packed = b"".join(bytes([len(s)]) + s for s in strings)
        capacity = parsed
        while capacity < len(old) and old[capacity] == 0:
            capacity += 1
        if len(packed) <= capacity:
            new = packed + bytes(capacity - len(packed)) + old[capacity:]
            result[start : start + size] = new
            new_start = start
        else:
            if allocation != "append":
                raise NEError(f"resource {key} exceeds verified original capacity; append was not selected")
            if capacity != len(old):
                raise NEError("nonzero trailing resource data prevents relocation")
            new_start = (len(result) + unit - 1) // unit * unit
            new_size = (len(packed) + unit - 1) // unit * unit
            if new_start // unit > 65535 or new_size // unit > 65535:
                raise NEError("resource offset/length cannot fit NE u16 alignment units")
            new = packed + bytes(new_size - len(packed))
            result.extend(bytes(new_start - len(result)))
            result.extend(new)
            struct.pack_into("<HH", result, resource["entry_file_offset"], new_start // unit, new_size // unit)
        changes.append(
            {
                "resource_key": key,
                "old_offset": start,
                "new_offset": new_start,
                "old_bytes": size,
                "new_bytes": len(new),
                "strings_changed": sorted(edits[key]),
            }
        )
    output = bytes(result)
    return output, {
        "ok": True,
        "no_edit_identity": False,
        "changed_resources": changes,
        "growth": len(output) - len(image.data),
        "unrelated_bytes_preserved": True,
        "segment_and_fixup_bytes_preserved": True,
        "source_sha256": image.identity["sha256"],
        "output_sha256": sha(output),
    }
