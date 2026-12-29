# SPDX-License-Identifier: GPL-2.0-only
"""Linear 2048 ISO-9660 and Mode 1 raw sectors. Track offsets are zero-based file LBAs."""

from __future__ import annotations

import hashlib
import re
from configparser import ConfigParser
from dataclasses import dataclass
from typing import Any

from . import native
from .errors import AdapterError, require
from .io import digest


def lba(msf: str) -> int:
    require(re.fullmatch(r"\d{2,3}:\d\d:\d\d", msf) is not None, "invalid MSF")
    minute, second, frame = map(int, msf.split(":"))
    require(second < 60 and frame < 75, "invalid time")
    return (minute * 60 + second) * 75 + frame


@dataclass(frozen=True)
class Track:
    number: int
    mode: str
    start: int
    stop: int


def tracks(sheet: str, sectors: int) -> list[Track]:
    entries: list[tuple[int, str, int, int]] = []
    if "[CloneCD]" in sheet:
        ccd = ConfigParser(interpolation=None, strict=True)
        ccd.read_string(sheet)
        for section in ccd.sections():
            if section.startswith("TRACK "):
                t = ccd[section]
                start = int(t["INDEX 1"])
                entries.append(
                    (
                        int(section[6:]),
                        {"0": "AUDIO", "1": "MODE1/2352"}.get(t["MODE"], "?"),
                        start,
                        t.getint("INDEX 0", fallback=start),
                    )
                )
    else:
        require(len(re.findall(r"(?im)^\s*FILE\s", sheet)) == 1, "single-file CUE required")
        for part in re.split(r"(?im)^\s*TRACK\s+", sheet)[1:]:
            number, mode = part.splitlines()[0].split()
            indices = re.findall(r"(?im)^\s*INDEX\s+(\d+)\s+(\S+)", part)
            parsed = {int(i): lba(value) for i, value in indices}
            require(len(parsed) == len(indices) and 1 in parsed, "invalid index table")
            entries.append((int(number), mode.upper(), parsed[1], parsed.get(0, parsed[1])))
    require(bool(entries), "empty track list")
    result = []
    for i, (n, mode, start, pregap) in enumerate(entries):
        stop = entries[i + 1][3] if i + 1 < len(entries) else sectors
        require(
            n == i + 1 and mode in ("AUDIO", "MODE1/2352") and 0 <= pregap <= start < stop <= sectors,
            "unsupported mode or invalid track bounds",
        )
        result.append(Track(n, mode, start, stop))
    return result


def _edc_entry(value: int) -> int:
    for _ in range(8):
        value = (value >> 1) ^ (0xD8018001 if value & 1 else 0)
    return value


_EDC = tuple(map(_edc_entry, range(256)))


def edc(data: bytes) -> int:
    check = 0
    for value in data:
        check = (check >> 8) ^ _EDC[(check ^ value) & 255]
    return check


def raw_payload(sector: bytes, index: int) -> bytes:
    frames = index + 150
    stamp = bytes(int(str(x), 16) for x in (frames // 4500, frames // 75 % 60, frames % 75))
    require(len(sector) == 2352 and sector[:16] == b"\0" + b"\xff" * 10 + b"\0" + stamp + b"\1", "bad Mode 1 sector")
    require(edc(sector[:2064]) == int.from_bytes(sector[2064:2068], "little"), "bad EDC")
    return sector[16:2064]


def mode1_payloads(block: bytes, first_sector: int) -> bytes:
    """Extract one bounded group in file LBA order, checking the first bad sector first."""
    require(len(block) % 2352 == 0 and first_sector >= 0, "bad Mode 1 sector")
    kernel = native.resolve("mode1_payloads", native.PACKAGE.parents[1])
    if kernel is not None:
        try:
            return bytes(kernel(bytes(block), first_sector))
        except ValueError as error:
            if str(error) in ("bad Mode 1 sector", "bad EDC"):
                raise AdapterError(str(error)) from error
            raise
    return b"".join(raw_payload(block[i:i + 2352], first_sector + i // 2352)
                    for i in range(0, len(block), 2352))


def both(data: bytes | bytearray, at: int, width: int) -> int:
    value = int.from_bytes(data[at : at + width], "little")
    require(
        at + 2 * width <= len(data) and value == int.from_bytes(data[at + width : at + 2 * width], "big"),
        "ISO dual endian mismatch",
    )
    return value


def extract_iso(
    data: bytes | bytearray, *, encoding: str = "ascii", max_bytes: int = 1 << 30, lbn_base: int = 0
) -> dict[str, bytes]:
    """Read a data track whose first 2048 bytes correspond to logical block lbn_base."""
    require(type(lbn_base) is int and 0 <= lbn_base < 2**32, "invalid ISO LBN base")
    require(len(data) % 2048 == 0, "partial sector")
    pvd = data[16 * 2048 : 17 * 2048]
    require(pvd[:7] == b"\1CD001\1" and both(pvd, 128, 2) == 2048, "unsupported ISO volume")
    length = (both(pvd, 80, 4) - lbn_base) * 2048
    require(17 * 2048 <= length <= len(data), "invalid declared ISO length")
    pending = [("", both(pvd, 158, 4) - lbn_base, both(pvd, 166, 4))]
    seen: set[int] = set()
    files = {}
    names: set[str] = set()
    while pending:
        folder, lbn, size = pending.pop()
        require(0 <= lbn and lbn not in seen and 0 < size <= length - lbn * 2048, "invalid ISO directory or cycle")
        seen.add(lbn)
        current = lbn * 2048
        end = current + size
        while current < end:
            count = data[current]
            if not count:
                current += 2048 - current % 2048
                continue
            require(
                count >= 34 and current + count <= end and current % 2048 + count <= 2048, "truncated directory record"
            )
            row = data[current : current + count]
            current += count
            require(
                not row[1] and not row[25] & 128 and row[26:28] == b"\0\0" and 0 < row[32] <= count - 33,
                "unsupported ISO record",
            )
            raw = row[33 : 33 + row[32]]
            if raw in (b"\0", b"\1"):
                continue
            name = raw.decode(encoding).split(";")[0]
            require(
                re.fullmatch(r'[^\\/:*?"<>|\x00-\x1f]+', name) is not None
                and name == name.rstrip(". ")
                and not re.fullmatch(r"(?i)(?:aux|nul|com[1-9]|prn|con|lpt[1-9])", name.split(".")[0]),
                "unsafe ISO name",
            )
            path = folder + name
            require(path.casefold() not in names and len(path) <= 1024, "duplicate or long ISO path")
            names.add(path.casefold())
            addr, amount = both(row, 2, 4) - lbn_base, both(row, 10, 4)
            require(0 <= addr and addr * 2048 + amount <= length, "extent outside ISO volume")
            if row[25] & 2:
                pending.append((path + "/", addr, amount))
            else:
                max_bytes -= amount
                require(max_bytes >= 0, "extraction budget exceeded")
                files[path] = bytes(memoryview(data)[addr * 2048 : addr * 2048 + amount])
    return files


def inspect_raw(
    raw: bytes, sheet: str, sub: bytes | None = None, *, lbn_origin: str = "track"
) -> dict[str, Any]:
    require(lbn_origin in ("track", "disc"), "expected track or disc LBN origin")
    require(
        len(raw) % 2352 == 0 and (sub is None or len(sub) == len(raw) // 2352 * 96), "track/subchannel length mismatch"
    )
    result = []
    view = memoryview(raw)
    for track in tracks(sheet, len(raw) // 2352):
        part = view[track.start * 2352 : track.stop * 2352]
        record: dict[str, Any] = {**vars(track), "sha256": hashlib.sha256(part).hexdigest()}
        if track.mode == "MODE1/2352":
            iso = bytearray((track.stop - track.start) * 2048)
            for offset in range(0, track.stop - track.start, 256):
                block = part[offset * 2352 : (offset + 256) * 2352]
                iso[offset * 2048 : (offset + 256) * 2048] = mode1_payloads(bytes(block), track.start + offset)
            base = track.start if lbn_origin == "disc" else 0
            files = extract_iso(iso, encoding="cp932", lbn_base=base)
            record["files"] = {n: digest(d) for n, d in files.items()}
        result.append(record)
    return {"tracks": result, "sub_sha256": digest(sub) if sub is not None else None}
