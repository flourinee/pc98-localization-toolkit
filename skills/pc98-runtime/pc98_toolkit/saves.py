# SPDX-License-Identifier: GPL-2.0-only
"""Explicit fixed-slot and return-stack migrations. Never scan arbitrary saves for matching integers."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from zlib import crc32

from .address_fields import Pointer
from .errors import require
from .io import digest, json_bytes, protect_inputs, read_json
from .io import publish as publish
from .native import relocate_fields

CHECKSUM_WIDTH = {"none": 0, "sum8": 1, "sum16le": 2, "sum16be": 2, "crc32le": 4}


def _tail(data: bytes, mode: str) -> bytes:
    if mode == "none":
        return b""
    if mode == "crc32le":
        return crc32(data).to_bytes(4, "little")
    size = CHECKSUM_WIDTH[mode]
    total = sum(data) % (1 << (8 * size))
    return total.to_bytes(size, "big" if mode == "sum16be" else "little")


AddressMap = dict[tuple[str, int], int]


@dataclass(frozen=True)
class SaveMaps:
    """Verified script boundaries shared by all the saves in a plan."""

    pages: dict[int | None, AddressMap]
    inputs: tuple[Path, ...]
    receipt: dict[str, Any]


def _index(binding: dict[str, Any], report: dict[str, Any]) -> AddressMap:
    require(
        isinstance(report, dict)
        and report.get("format") == "pc98-relocation-v1"
        and report["audit"]["ok"] is True
        and all(report[k] == binding[k] for k in ("source_sha256", "output_sha256")),
        "save/script version mismatch",
    )
    addresses: dict[tuple[str, int], int] = {}
    for row in report["records"]:
        for part in ("", "_end"):
            key = part, row["before" + part]
            require(key not in addresses, "ambiguous record boundary")
            addresses[key] = row["after" + part]
    return addresses


def load_save_maps(config: dict[str, Any], resolve: Callable[[str], Path]) -> SaveMaps:
    """Resolve either a legacy single map or a set of ID-bound page reports."""
    profile = config["profile"]
    require(isinstance(profile, dict), "expected a save profile")
    definitions: dict[int | None, dict[str, Any]] = {}
    if "pages" in config:
        pages = config["pages"]
        require(
            isinstance(pages, dict) and bool(pages) and not {"relocation", "map_sha256"} & config.keys(),
            "expected a nonempty page table instead of a single relocation map",
        )
        for name, entry in pages.items():
            require(name.isdecimal() and str(int(name)) == name and isinstance(entry, dict), "invalid save page ID")
            definitions[int(name)] = entry
    else:
        definitions[None] = config
    indexes: dict[int | None, AddressMap] = {}
    paths: list[Path] = []
    hashes: dict[str, str] = {}
    versions: dict[str, tuple[str, str]] = {}
    links = []
    for page, definition in definitions.items():
        path = resolve(definition["relocation"])
        paths.append(path)
        raw = path.read_bytes()
        require(digest(raw) == definition["map_sha256"], "untrusted relocation map")
        report = json.loads(raw)
        indexes[page] = _index(profile if page is None else definition, report)
        if page is not None:
            stream = definition["file"]
            require(stream == report["file"] and stream not in versions, "duplicate or mismatched script file")
            hashes[str(page)] = definition["map_sha256"]
            versions[stream] = report["source_sha256"], report["output_sha256"]
            links.extend(report.get("links", []))
    for link in links:
        require(
            versions.get(link["page"]) == (link["source_sha256"], link["output_sha256"]),
            "missing or inconsistent linked script version",
        )
    receipt = {"page_map_sha256": hashes} if hashes else {"map_sha256": config["map_sha256"]}
    return SaveMaps(indexes, tuple(paths), receipt)


def convert_save(data: bytes, profile: dict[str, Any], report: dict[str, Any] | SaveMaps) -> bytes:
    pages = report.pages if isinstance(report, SaveMaps) else {None: _index(profile, report)}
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
    fields = []
    slots: set[int] = set()
    metadata: set[int] = set()
    for field in profile["fields"]:
        pointer = Pointer(**field["pointer"])
        require(pointer.width in (1, 2, 4), "invalid slot width")
        limit = 1 << (8 * pointer.width)
        empty = field.get("sentinels", [])
        require(
            isinstance(empty, list) and all(type(value) is int and 0 <= value < limit for value in empty),
            "invalid raw slot sentinel",
        )
        stride = field.get("stride", pointer.width)
        require(type(stride) is int and stride >= pointer.width, "invalid stack stride")
        fixed = field.get("page")
        selector = Pointer(**field["page_pointer"]) if "page_pointer" in field else None
        require(
            int("page" in field) + int(selector is not None) == int(None not in pages),
            "declare exactly one page or page_pointer for each multi-page save field",
        )
        if "page" in field:
            require(type(fixed) is int and fixed in pages, "unknown fixed script page")
        page_stride = field.get("page_stride", stride)
        require(type(page_stride) is int and page_stride >= 0, "invalid page stride")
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
            page = fixed
            if selector is not None:
                location = replace(selector, offset=selector.offset + i * page_stride)
                require(
                    len(header) <= location.offset and location.offset + location.width <= end,
                    "script page selector outside save",
                )
                page = location.address(data)
                metadata.update(range(location.offset, location.offset + location.width))
            # Sentinels are raw unsigned field values, before base, sign or scaling.
            if int.from_bytes(data[old.offset : stop], "big" if old.big else "little") in empty:
                continue
            require(page in pages, f"unknown script page {page}")
            addresses = pages[page]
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
    report = load_save_maps(config, lambda name: plan.parent / name)
    sources = [plan.parent / name for name in config["saves"]]
    require(bool(sources) and len({s.name.casefold() for s in sources}) == len(sources), "empty or duplicate saves")
    protect_inputs(output, [plan, *report.inputs, *sources])
    files = {}
    details = []
    for path in sources:
        data = path.read_bytes()
        converted = convert_save(data, config["profile"], report)
        files["saves/" + path.name] = converted
        details.append({"name": path.name, "original": digest(data), "converted": digest(converted)})
    result = {"format": "pc98-save-migration-v1", "ok": True, "saves": details, **report.receipt}
    files["migration.json"] = json_bytes(result)
    publish(output, files)
    return result
