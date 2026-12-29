# SPDX-License-Identifier: GPL-2.0-only
"""Explicit fixed-slot and return-stack migrations. Never scan arbitrary saves for matching integers."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from zlib import crc32

from .io import digest, json_bytes, protect_inputs, read_json
from .native import relocate_fields
from .relocation import Pointer
from .static_op_spec import require
from .targets import publish


def convert_save(data: bytes, profile: dict[str, Any], report: dict[str, Any]) -> bytes:
    require(
        report["format"] == "pc98-relocation-v1"
        and report["audit"]["ok"]
        and all(report[k] == profile[k] for k in ("source_sha256", "output_sha256")),
        "save/script version mismatch",
    )
    header = bytes.fromhex(profile["header"])
    replacement = bytes.fromhex(profile.get("new_header", profile["header"]))
    require(
        len(data) == profile["size"] and bool(header) and data.startswith(header) and len(replacement) == len(header),
        "save header/size mismatch",
    )
    end = len(data) - (4 if profile.get("crc32_tail") else 0)
    if end < len(data):
        require(end >= len(header) and crc32(data[:end]) == int.from_bytes(data[end:], "little"), "bad save CRC")
    addresses: dict[tuple[str, int], int] = {}
    for row in report["records"]:
        for part in ("", "_end"):
            key = part, row["before" + part]
            require(key not in addresses, "ambiguous record boundary")
            addresses[key] = row["after" + part]
    fields = []
    for field in profile["fields"]:
        pointer = Pointer(**field["pointer"])
        count = 1
        if "count_offset" in field:
            index = field["count_offset"]
            require(len(header) <= index < end, "stack count outside save")
            count = data[index]
            require(count <= field["max_count"], "invalid stack depth")
        for i in range(count):
            old = Pointer(**{**field["pointer"], "offset": pointer.offset + i * field.get("stride", pointer.width)})
            require(len(header) <= old.offset and old.offset + old.width <= end, "protected save bytes")
            address = old.address(data)
            boundary = ("_end" if field.get("return_after") else "", address)
            require(boundary in addresses, f"unknown script address {address}")
            new = Pointer(**{**vars(old), **field.get("destination", {})})
            require(new.offset == old.offset and new.width == old.width, "cannot resize save slots")
            fields.append(new.field(addresses[boundary]))
    result = relocate_fields(replacement + data[len(header) : end], sorted(fields))
    return result + (crc32(result).to_bytes(4, "little") if end < len(data) else b"")


def migrate(plan: Path, output: Path) -> dict[str, Any]:
    config = read_json(plan)
    table = plan.parent / config["relocation"]
    raw = table.read_bytes()
    require(digest(raw) == config["map_sha256"], "untrusted relocation map")
    import json

    report = json.loads(raw)
    sources = [plan.parent / name for name in config["saves"]]
    require(bool(sources) and len({s.name.casefold() for s in sources}) == len(sources), "empty or duplicate saves")
    protect_inputs(output, [plan, table, *sources])
    files = {}
    details = []
    for path in sources:
        data = path.read_bytes()
        converted = convert_save(data, config["profile"], report)
        files["saves/" + path.name] = converted
        details.append({"name": path.name, "original": digest(data), "converted": digest(converted)})
    result = {"format": "pc98-save-migration-v1", "ok": True, "saves": details, "map_sha256": digest(raw)}
    files["migration.json"] = json_bytes(result)
    publish(output, files)
    return result
