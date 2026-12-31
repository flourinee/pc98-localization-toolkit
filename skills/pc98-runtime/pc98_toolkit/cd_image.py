# SPDX-License-Identifier: GPL-2.0-only
"""Reproducible small ISO-9660 Level 1 data discs with both endian path tables."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Literal

from .disc import extract_iso
from .errors import require

SECTOR = 2048


def dual(number: int, width: int) -> bytes:
    return number.to_bytes(width, "little") + number.to_bytes(width, "big")


def record(lbn: int, amount: int, is_dir: bool, name: bytes) -> bytes:
    length = 33 + len(name)
    return (
        bytes([length + (length % 2), 0])
        + dual(lbn, 4)
        + dual(amount, 4)
        + bytes([100, 1, 1, 0, 0, 0, 0])
        + bytes([2 * is_dir, 0, 0])
        + dual(1, 2)
        + bytes([len(name)])
        + name
        + bytes(length % 2)
    )


def build_iso(files: Mapping[str, bytes], volume: str = "PC98", *, lbn_base: int = 0) -> bytes:
    """Return the data track alone. Sector zero of the track is numbered lbn_base."""
    require(type(lbn_base) is int and 0 <= lbn_base < 2**32, "invalid ISO LBN base")
    require(bool(files) and re.fullmatch("[A-Z0-9_]{1,32}", volume) is not None, "empty or invalid volume")
    children: dict[str, set[str]] = {"": set()}
    for path in files:
        parts = path.split("/")
        require(
            len(parts) <= 8 and re.fullmatch(r"[A-Z0-9_]{1,8}\.[A-Z0-9_]{1,3}", parts[-1]) is not None,
            "expected an uppercase 8.3 file",
        )
        parent = ""
        for item in parts[:-1]:
            require(re.fullmatch("[A-Z0-9_]{1,8}", item) is not None, "invalid directory")
            directory = parent + item + "/"
            children[parent].add(directory)
            children.setdefault(directory, set())
            parent = directory
        children[parent].add(path)
    directories = sorted(children, key=lambda p: (p.count("/"), p))
    require(len(directories) <= 65535, "too many directories")
    indices = {p: i + 1 for i, p in enumerate(directories)}
    parents = {p: "/".join(p.split("/")[:-2]) + ("/" if p.count("/") > 1 else "") for p in directories}
    offsets = {p: 0 for p in (*directories, *files)}
    sizes = {**{p: len(b) for p, b in files.items()}, **{p: 0 for p in directories}}

    def table(order: Literal["little", "big"]) -> bytes:
        raw = bytearray()
        for directory in directories:
            key = directory.rstrip("/").split("/")[-1].encode() or b"\0"
            raw.extend(
                bytes([len(key), 0])
                + (lbn_base + offsets[directory]).to_bytes(4, order)
                + indices[parents[directory]].to_bytes(2, order)
                + key
                + bytes(len(key) % 2)
            )
        return bytes(raw)

    def listing(directory: str) -> bytes:
        entries = [(directory, b"\0"), (parents[directory], b"\1")]
        # ECMA-119 9.3 compares names before extensions. Level 1 here always emits version 1.
        for path in sorted(children[directory], key=lambda p: p[len(directory) :].rstrip("/").partition(".")):
            name = path[len(directory) :].rstrip("/") + ("" if path in children else ";1")
            entries.append((path, name.encode("ascii")))
        payload = bytearray()
        for filename, raw in entries:
            entry = record(lbn_base + offsets[filename], sizes[filename], filename in children, raw)
            if len(payload) % SECTOR + len(entry) > SECTOR:
                payload.extend(bytes(-len(payload) % SECTOR))
            payload.extend(entry)
        return bytes(payload) + bytes(-len(payload) % SECTOR)

    size = len(table("little"))
    sectors = (size + 2047) // 2048
    cursor = 18 + 2 * sectors
    for path in [*directories, *sorted(files)]:
        if path in children:
            sizes[path] = len(listing(path))
        offsets[path] = cursor
        cursor += (sizes[path] + 2047) // 2048
        require(lbn_base + cursor < 2**32, "volume space overflow")
    image = bytearray(cursor * 2048)

    def put(lbn: int, payload: bytes) -> None:
        image[lbn * 2048 : lbn * 2048 + len(payload)] = payload

    pvd = bytearray(2048)
    pvd[:7] = b"\1CD001\1"
    pvd[8:72] = b" " * 32 + volume.encode().ljust(32)
    pvd[80:88] = dual(lbn_base + cursor, 4)
    pvd[120:140] = dual(1, 2) * 2 + dual(2048, 2) + dual(size, 4)
    pvd[140:144] = (lbn_base + 18).to_bytes(4, "little")
    pvd[148:152] = (lbn_base + 18 + sectors).to_bytes(4, "big")
    pvd[156:190] = record(lbn_base + offsets[""], sizes[""], True, b"\0")
    pvd[190:813] = b" " * 623
    pvd[813:881] = (b"0" * 16 + b"\0") * 4
    pvd[881] = 1
    put(16, bytes(pvd))
    put(17, b"\xffCD001\1")
    put(18, table("little"))
    put(18 + sectors, table("big"))
    for path in directories:
        put(offsets[path], listing(path))
    for path, data in files.items():
        put(offsets[path], data)
    result = bytes(image)
    require(extract_iso(result, lbn_base=lbn_base) == files, "ISO verification failed")
    return result
