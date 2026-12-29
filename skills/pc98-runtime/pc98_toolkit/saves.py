# SPDX-License-Identifier: GPL-2.0-only
"""Explicit fixed-slot and return-stack migrations. Never scan arbitrary saves for matching integers."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any
from zlib import crc32

from .io import digest, json_bytes, protect_inputs, read_json
from .native import relocate_fields
from .relocation import Pointer
from .errors import require
from .io import publish as publish


CHECKSUM_WIDTH = {"none": 0, "sum8": 1, "sum16le": 2, "sum16be": 2, "crc32le": 4}


def _tail(data: bytes, mode: str) -> bytes:
    if mode == "none":
        return b""
    if mode == "crc32le":
        return crc32(data).to_bytes(4, "little")
    size = CHECKSUM_WIDTH[mode]
    total = sum(data) % (1 << (8 * size))
    return total.to_bytes(size, "big" if mode == "sum16be" else "little")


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
    require(not ("checksum" in profile and "crc32_tail" in profile), "multiple save checksum declarations")
    mode = profile.get("checksum", "crc32le" if profile.get("crc32_tail") else "none")
    require(mode in CHECKSUM_WIDTH, "unknown save checksum")
    end = len(data) - CHECKSUM_WIDTH[mode]
    require(end >= len(header) and _tail(data[:end], mode) == data[end:], "bad save CRC or checksum")
    addresses: dict[tuple[str, int], int] = {}
    for row in report["records"]:
        for part in ("", "_end"):
            key = part, row["before" + part]
            require(key not in addresses, "ambiguous record boundary")
            addresses[key] = row["after" + part]
    fields = []
    slots: set[int] = set()
    metadata: set[int] = set()
    for field in profile["fields"]:
        pointer = Pointer(**field["pointer"])
        require(pointer.width in (1, 2, 4), "invalid slot width")
        limit = 1 << (8 * pointer.width)
        empty = field.get("sentinels", [])
        require(isinstance(empty, list) and all(type(value) is int and 0 <= value < limit for value in empty),
                "invalid raw slot sentinel")
        stride = field.get("stride", pointer.width)
        require(type(stride) is int and stride >= pointer.width, "invalid stack stride")
        count = 1
        if "count_offset" in field:
            index = field["count_offset"]
            require(len(header) <= index < end, "stack count outside save")
            metadata.add(index)
            count = data[index]
            require(count <= field["max_count"], "invalid stack depth")
        for i in range(count):
            old = replace(pointer, offset=pointer.offset + i * stride)
            stop = old.offset + old.width
            require(len(header) <= old.offset and stop <= end, "protected save bytes")
            slot = range(old.offset, stop)
            require(slots.isdisjoint(slot), "overlapping save slots")
            slots.update(slot)
            # Sentinels are raw unsigned field values, before base, sign or scaling.
            if int.from_bytes(data[old.offset:stop], "big" if old.big else "little") in empty:
                continue
            address = old.address(data)
            boundary = ("_end" if field.get("return_after") else "", address)
            require(boundary in addresses, f"unknown script address {address}")
            new = replace(old, **field.get("destination", {}))
            require(new.offset == old.offset and new.width == old.width, "cannot resize save slots")
            update = new.field(addresses[boundary])
            require(update[2] % limit not in empty, "relocated address collides with empty slot sentinel")
            fields.append(update)
    require(metadata.isdisjoint(slots), "save slots overlap stack metadata")
    result = relocate_fields(replacement + data[len(header) : end], sorted(fields))
    return result + _tail(result, mode)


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
