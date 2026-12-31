# SPDX-License-Identifier: GPL-2.0-only
"""AliceSoft DRI and ALD sectors, stored bounds and lossless rewrites."""

from __future__ import annotations

import struct
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from itertools import pairwise

from ..errors import ToolkitError


@dataclass(frozen=True)
class Entry:
    start: int
    offset: int
    size: int
    end: int
    name: str = ""
    timestamp: int = 0
    logical_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class Archive:
    raw: bytes
    entries: tuple[Entry, ...]
    ald: bool

    def payload(self, index: int) -> bytes:
        entry = self.entries[index]
        return self.raw[entry.offset : entry.offset + entry.size]

    def resource(self, index: int) -> bytes:
        """Strip only a declared DRI ZL payload's verified sector padding."""
        data = self.payload(index)
        if self.ald or not data.startswith((b"ZL4\0", b"ZL8\0")):
            return data
        end = 16 + struct.unpack_from("<I", data, 4)[0]
        if (end + 255) & ~255 != len(data) or any(data[end:]):
            raise ToolkitError("invalid DRI ZL length or sector padding")
        return data[:end]

    def rebuild(self, replacements: Mapping[int, bytes]) -> bytes:
        """Keep untouched records, header extensions, mapping tables and footer opaque."""
        for i, data in replacements.items():
            if type(i) is not int or not 0 <= i < len(self.entries) or not isinstance(data, bytes):
                raise ToolkitError("expected physical entry index and bytes")
        out = bytearray(self.raw[: self.entries[0].start])
        for i, entry in enumerate(self.entries):
            self._pointer(out, i)
            if i not in replacements or replacements[i] == self.payload(i):
                out += self.raw[entry.start : entry.end]
                continue
            data = replacements[i]
            if self.ald:
                header = bytearray(self.raw[entry.start : entry.offset])
                struct.pack_into("<I", header, 4, len(data))
                out += header
            elif not entry.size:
                raise ToolkitError("cannot replace an absent DRI link table")
            elif not data:
                raise ToolkitError("empty DRI entries cannot be represented")
            out += data
            out += bytes(-len(out) % 256)
        self._pointer(out, len(self.entries))
        out += self.raw[self.entries[-1].end :]
        return bytes(out)

    def rebuild_checked(self, edits: Iterable[tuple[int, bytes]], reopen: Callable[[bytes], Archive]) -> bytes:
        """Merge edits by physical index, reopen once and verify every entry before publication."""
        replacements: dict[int, bytes] = {}
        for index, content in edits:
            if index in replacements:
                raise ToolkitError("duplicate physical entry index")
            replacements[index] = content
        data = self.rebuild(replacements)
        result = reopen(data)
        if result.ald != self.ald or len(result.entries) != len(self.entries):
            raise ToolkitError("archive layout verification failed")
        for i, entry in enumerate(self.entries):
            other = result.entries[i]
            if (entry.name, entry.timestamp, entry.logical_ids) != (other.name, other.timestamp, other.logical_ids):
                raise ToolkitError("archive entry metadata changed")
            expected = replacements[i] if i in replacements else self.payload(i)
            if not self.ald and len(expected) % 256:
                expected += bytes(-len(expected) % 256)
            if result.payload(i) != expected:
                raise ToolkitError("entry verification failed")
        return data

    def _pointer(self, out: bytearray, index: int) -> None:
        width = 3 if self.ald else 2
        sector = len(out) // 256 + int(not self.ald)
        if sector >= 1 << (width * 8):
            raise ToolkitError("sector address overflow")
        slot = (index + int(self.ald)) * width
        out[slot : slot + width] = sector.to_bytes(width, "little")


def _pointers(raw: bytes, width: int, allow_empty_table: bool) -> list[int]:
    def read(pos: int) -> int:
        value = int.from_bytes(raw[pos : pos + width], "little")
        return (value - int(width == 2)) * 256

    last = read(0)
    if not 0 < last < len(raw):
        raise ToolkitError("invalid archive directory")
    pointers = [last]
    for cursor in range(width, last - width + 1, width):
        word = read(cursor)
        if word <= 0:
            if any(raw[cursor : cursor + width]):
                raise ToolkitError("invalid one-based sector")
            break
        empty_table = allow_empty_table and cursor == width and word == last
        if not empty_table and not pointers[-1] < word <= len(raw):
            raise ToolkitError("unordered or out-of-file sector")
        pointers.append(word)
    return pointers


def read_dri(raw: bytes, *, allow_empty_table: bool = False) -> Archive:
    """Entry zero is typically the resource table, not a script."""
    positions = _pointers(raw, 2, allow_empty_table)
    if positions[-1] != len(raw):
        raise ToolkitError("DRI directory must end at physical EOF")
    entries = tuple(Entry(a, a, b - a, b) for a, b in pairwise(positions))
    return Archive(raw, entries, False)


def read_ald(raw: bytes, *, disk: int = 1, allow_empty_table: bool = False) -> Archive:
    """Resolve one disk's 1-based logical aliases without guessing from filenames."""
    positions = _pointers(raw, 3, allow_empty_table)
    if len(positions) < 3 or type(disk) is not int or not 1 <= disk <= 255:
        raise ToolkitError("invalid ALD disk or empty directory")
    aliases: dict[int, list[int]] = {}
    for i, pos in enumerate(range(positions[0], positions[1] - 2, 3), 1):
        number, local = struct.unpack_from("<BH", raw, pos)
        if number == disk and local:
            if local > len(positions) - 2:
                raise ToolkitError("ALD mapping points outside the local archive")
            aliases.setdefault(local - 1, []).append(i)
    entries = []
    for i, (start, end) in enumerate(pairwise(positions[1:])):
        header, size, timestamp = struct.unpack_from("<IIQ", raw, start)
        offset = start + header
        if header < 17 or offset + size > end:
            raise ToolkitError("invalid ALD entry bounds")
        name, sep, _ = raw[start + 16 : offset].partition(b"\0")
        if not sep:
            raise ToolkitError("unterminated ALD filename")
        entries.append(Entry(start, offset, size, end, name.decode("cp932"), timestamp, tuple(aliases.get(i, ()))))
    return Archive(raw, tuple(entries), True)
