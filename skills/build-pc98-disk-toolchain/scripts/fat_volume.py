# SPDX-License-Identifier: GPL-2.0-only
"""Conservative FAT12/16 short-name editing inside an existing bounded volume."""

import codecs
import math
import struct
import sys
from itertools import islice
from pathlib import Path
from typing import Any

from disk_formats import DiskError, sha

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.binary import u16le as u16
from pc98_toolkit.binary import u32le as u32


def fat_word(old: int, bits: int, cluster: int, value: int) -> int:
    if bits == 16:
        return value
    return (old & 15) | (value << 4) if cluster & 1 else (old & 0xF000) | value


def name_checksum(name: bytes | bytearray) -> int:
    value = 0
    for byte in name:
        value = (((value & 1) << 7) + (value >> 1) + byte) & 255
    return value


def components(path: str) -> tuple[str, ...]:
    if not isinstance(path, str) or not path or path.startswith(("/", "\\")) or "\\" in path:
        raise DiskError("DOS path must be a slash-separated relative short-name path")
    parts = tuple(path.split("/"))
    if any(not p or p in (".", "..") or any(ord(c) < 32 or c in '/\\:*?"<>|' for c in p) for p in parts):
        raise DiskError("unsafe DOS path")
    return parts


def short_name(raw: bytes | bytearray, encoding: str) -> str:
    name = bytearray(raw[:11])
    if name[0] == 5:
        name[0] = 0xE5
    try:
        stem = bytes(name[:8]).rstrip(b" ").decode(encoding)
        ext = bytes(name[8:11]).rstrip(b" ").decode(encoding)
    except UnicodeError as error:
        raise DiskError("filename decoding failed; confirm filename_encoding") from error
    if not stem:
        raise DiskError("empty active short name")
    return stem + ("." + ext if ext else "")


def encode_short_name(name: str, encoding: str) -> bytes:
    if len(components(name)) != 1 or name.count(".") > 1 or name != name.strip(" ."):
        raise DiskError("new entries require one strict 8.3 name")
    if any(c in " +,;=[]" for c in name):
        raise DiskError("unsupported characters in a new DOS short name")
    # Uppercase Unicode ASCII characters before encoding; never alter DBCS trail bytes.
    name = "".join(c.upper() if "a" <= c <= "z" else c for c in name)
    stem, _, ext = name.partition(".")
    try:
        a, b = stem.encode(encoding), ext.encode(encoding)
    except UnicodeError as error:
        raise DiskError("new name is not encodable") from error
    if not 1 <= len(a) <= 8 or len(b) > 3:
        raise DiskError("new name exceeds its encoded 8.3 byte fields")
    raw = bytearray(a.ljust(8, b" ") + b.ljust(3, b" "))
    if raw[0] == 0xE5:
        raw[0] = 5
    encoded = bytes(raw)
    if short_name(encoded, encoding) != name:
        raise DiskError(f"short name does not round-trip in {encoding}: {name}")
    return encoded


class FatVolume:
    def __init__(self, disk: bytes | bytearray, region: dict[str, Any], encoding: str = "cp932") -> None:
        codecs.lookup(encoding)
        self.data = bytearray(disk)
        self.region = dict(region)
        self.offset: int = region["offset"]
        self.limit: int = region["bytes"]
        self.encoding = encoding
        self.writes: list[tuple[int, int]] = []
        off: int = self.offset
        if off < 0 or self.limit < 36 or off + self.limit > len(disk):
            raise DiskError("volume bounds outside disk")
        if self.data[off] not in (0xEB, 0xE9):
            raise DiskError("no supported DOS FAT boot/BPB; use a project filesystem adapter")
        self.bps = u16(self.data, off + 11)
        self.spc = self.data[off + 13]
        reserved = u16(self.data, off + 14)
        self.copies = self.data[off + 16]
        self.root_count = u16(self.data, off + 17)
        total = u16(self.data, off + 19) or u32(self.data, off + 32)
        self.media = self.data[off + 21]
        spf = u16(self.data, off + 22)
        if self.bps not in (256, 512, 1024, 2048, 4096) or not 1 <= self.spc <= 128 or self.spc & (self.spc - 1):
            raise DiskError("unsupported FAT sector/cluster geometry")
        if not reserved or not self.copies or not self.root_count or not spf or not total:
            raise DiskError("not a supported FAT12/16 BPB (FAT32 and BPB-less formats need adapters)")
        self.total_bytes = total * self.bps
        if self.total_bytes > self.limit:
            raise DiskError("FAT volume exceeds confirmed partition bounds")
        root_sectors = (self.root_count * 32 + self.bps - 1) // self.bps
        metadata = reserved + self.copies * spf + root_sectors
        if metadata >= total:
            raise DiskError("FAT metadata consumes or exceeds volume")
        self.cluster_bytes = self.spc * self.bps
        self.cluster_count = (total - metadata) // self.spc
        self.bits = 12 if self.cluster_count < 4085 else 16
        if self.cluster_count >= 65525:
            raise DiskError("FAT32-sized volume is unsupported")
        self.fat_bytes = spf * self.bps
        if self.fat_bytes * 8 // self.bits < self.cluster_count + 2:
            raise DiskError("FAT table is too short for the data area")
        self.fat_start = off + reserved * self.bps
        self.root_start = self.fat_start + self.copies * self.fat_bytes
        self.data_start = off + metadata * self.bps
        self.eoc = 0xFF8 if self.bits == 12 else 0xFFF8
        self.reserved_value = 0xFF0 if self.bits == 12 else 0xFFF0
        self.max_cluster = min(self.cluster_count + 1, self.reserved_value - 1)
        if self.get_fat(0) != ((0xF00 if self.bits == 12 else 0xFF00) | self.media):
            raise DiskError("FAT media marker differs from BPB")
        first = self.get_fat(1) | (0xC000 if self.bits == 16 else 0)
        if first < self.eoc:
            raise DiskError("invalid FAT reserved entry")
        self._next_free: int = 2
        self.scan()

    def get_fat(self, cluster: int) -> int:
        pos = self.fat_start + (cluster * 3 // 2 if self.bits == 12 else cluster * 2)
        word = u16(self.data, pos)
        return ((word >> 4) if cluster & 1 else word & 0xFFF) if self.bits == 12 else word

    def write(self, pos: int, content: bytes | bytearray) -> None:
        if pos < self.offset or pos + len(content) > self.offset + self.total_bytes:
            raise DiskError("write leaves confirmed FAT volume")
        if self.data[pos : pos + len(content)] != content:
            self.data[pos : pos + len(content)] = content
            self.writes.append((pos, pos + len(content)))

    def set_fat(self, cluster: int, value: int) -> None:
        if not 2 <= cluster <= self.max_cluster:
            raise DiskError("attempt to allocate a reserved/out-of-range cluster")
        if value == 0:
            self._next_free = min(self._next_free, cluster)
            self.owners.pop(cluster, None)
        relative = cluster * 3 // 2 if self.bits == 12 else cluster * 2
        for copy in range(self.copies):
            pos = self.fat_start + copy * self.fat_bytes + relative
            word = fat_word(u16(self.data, pos), self.bits, cluster, value)
            self.write(pos, struct.pack("<H", word))

    def cluster_offset(self, cluster: int) -> int:
        if not 2 <= cluster <= self.max_cluster:
            raise DiskError("cluster outside usable data range")
        return self.data_start + (cluster - 2) * self.cluster_bytes

    def chain(self, start: int) -> list[int]:
        result, seen = [], set()
        cluster = start
        while cluster:
            if cluster in seen:
                raise DiskError("cyclic FAT cluster chain")
            self.cluster_offset(cluster)
            result.append(cluster)
            seen.add(cluster)
            value = self.get_fat(cluster)
            if value >= self.eoc:
                return result
            if value < 2 or value >= self.reserved_value or value > self.max_cluster:
                raise DiskError("broken, bad, reserved or out-of-range FAT link")
            cluster = value
        return result

    def slots(self, clusters: list[int] | None) -> list[int]:
        if clusters is None:
            return [self.root_start + n * 32 for n in range(self.root_count)]
        return [self.cluster_offset(c) + n for c in clusters for n in range(0, self.cluster_bytes, 32)]

    def check_lfn(self, pending: list[int], name: bytes | bytearray) -> None:
        if not pending:
            return
        count = len(pending)
        if count > 20:
            raise DiskError("overlong LFN sequence")
        for index, pos in enumerate(pending):
            raw = self.data[pos : pos + 32]
            order = (count - index) | (0x40 if index == 0 else 0)
            if raw[0] != order or raw[12] != 0 or raw[13] != name_checksum(name) or raw[26:28] != b"\0\0":
                raise DiskError("invalid/orphan LFN metadata; no automatic filesystem repair")

    def _register_scanned_entry(
        self,
        parent: tuple[str, ...],
        pos: int,
        raw: bytearray,
        associated: list[int],
        self_cluster: int,
        pending_dirs: list[tuple[tuple[str, ...], list[int] | None, int, int]],
    ) -> None:
        attr = raw[11]
        name = short_name(raw, self.encoding)
        start, size = u16(raw, 26), u32(raw, 28)
        components(name)
        path = parent + (name,)
        key = tuple(p.casefold() for p in path)
        if key in self.entries:
            raise DiskError("duplicate/case-colliding DOS path")
        is_dir = bool(attr & 0x10)
        chain = self.chain(start)
        if (size and not chain) or size > len(chain) * self.cluster_bytes or (is_dir and (not chain or size)):
            raise DiskError("file size/directory does not match its FAT allocation")
        for cluster in chain:
            if cluster in self.owners:
                raise DiskError("cross-linked files/directories")
            self.owners[cluster] = key
        entry = {
            "id": f"entry-{pos:08x}",
            "path": "/".join(path),
            "parts": path,
            "offset": pos,
            "raw_hex": bytes(raw).hex(),
            "attributes": attr,
            "size": size,
            "start_cluster": start,
            "clusters": chain,
            "is_directory": is_dir,
            "lfn_offsets": associated,
        }
        self.entries[key] = entry
        if is_dir:
            self.directories[key] = chain
            pending_dirs.append((path, chain, start, self_cluster))

    def scan(self) -> None:
        self._next_free = 2
        self._slot_cache: dict[tuple[str, ...], list[int]] = {}
        self._slot_cursor: dict[tuple[str, ...], int] = {}
        first = self.data[self.fat_start : self.fat_start + self.fat_bytes]
        for copy in range(1, self.copies):
            pos = self.fat_start + copy * self.fat_bytes
            if self.data[pos : pos + self.fat_bytes] != first:
                raise DiskError("FAT copies disagree; do not guess the authoritative copy")
        self.entries: dict[tuple[str, ...], dict[str, Any]] = {}
        self.directories: dict[tuple[str, ...], list[int] | None] = {(): None}
        self.owners: dict[int, tuple[str, ...]] = {}
        pending_dirs: list[tuple[tuple[str, ...], list[int] | None, int, int]] = [((), None, 0, 0)]
        while pending_dirs:
            parent, clusters, self_cluster, parent_cluster = pending_dirs.pop()
            lfn: list[int] = []
            dots: set[str] = set()
            for pos in self.slots(clusters):
                raw = self.data[pos : pos + 32]
                if raw[0] == 0:
                    if lfn:
                        raise DiskError("orphan LFN at directory end")
                    break
                if raw[0] == 0xE5:
                    if lfn:
                        raise DiskError("orphan LFN before deleted entry")
                    continue
                attr = raw[11]
                if attr == 0x0F:
                    lfn.append(pos)
                    continue
                self.check_lfn(lfn, raw[:11])
                associated = lfn
                lfn = []
                if attr & 0xC0 or attr & 0x18 == 0x18:
                    raise DiskError("unsupported active directory attribute bits")
                if attr & 8:
                    continue  # Labels use one 11-byte field, not an 8.3 filename.
                name = short_name(raw, self.encoding)
                if name in (".", ".."):
                    expected = self_cluster if name == "." else parent_cluster
                    if (
                        not parent
                        or attr != 0x10
                        or u16(raw, 26) != expected
                        or u32(raw, 28)
                        or associated
                        or name in dots
                    ):
                        raise DiskError("invalid dot-directory reference")
                    dots.add(name)
                    continue
                self._register_scanned_entry(parent, pos, raw, associated, self_cluster, pending_dirs)
            if lfn:
                raise DiskError("unterminated LFN sequence")
            if parent and dots != {".", ".."}:
                raise DiskError("subdirectory lacks dot/parent records")

    def contents(self, entry: dict[str, Any]) -> bytes:
        return b"".join(
            self.data[self.cluster_offset(c) : self.cluster_offset(c) + self.cluster_bytes] for c in entry["clusters"]
        )[: entry["size"]]

    def records(self) -> list[dict[str, Any]]:
        result = []
        for entry in sorted(self.entries.values(), key=lambda e: e["offset"]):
            record = {k: v for k, v in entry.items() if k != "parts"}
            if not entry["is_directory"]:
                record["sha256"] = sha(self.contents(entry))
            result.append(record)
        return result

    def info(self) -> dict[str, Any]:
        # Inspect the verified first FAT once, excluding reserved IDs and padding.
        free = orphan = 0
        if self.bits == 16:
            table = memoryview(self.data)[self.fat_start + 4 : self.fat_start + 2 * (self.max_cluster + 1)]
            values = (value for (value,) in struct.iter_unpack("<H", table))
        else:
            values = (self.get_fat(c) for c in range(2, self.max_cluster + 1))
        for cluster, value in enumerate(values, 2):
            if not value:
                free += 1
            elif cluster not in self.owners:
                orphan += 1
        return {
            "fat_type": f"FAT{self.bits}",
            "volume_bytes": self.total_bytes,
            "logical_sector_bytes": self.bps,
            "cluster_bytes": self.cluster_bytes,
            "data_clusters": self.cluster_count,
            "fat_copies": self.copies,
            "free_clusters": free,
            "free_bytes": free * self.cluster_bytes,
            "unreferenced_or_bad_allocations": orphan,
            "files": sum(not e["is_directory"] for e in self.entries.values()),
            "directories": len(self.directories) - 1,
            "filename_encoding": self.encoding,
        }

    def find(self, path: str) -> dict[str, Any]:
        key = tuple(p.casefold() for p in components(path))
        if key not in self.entries:
            raise DiskError("path absent from FAT volume: " + path)
        return self.entries[key]

    def allocate(self, count: int) -> list[int]:
        free = list(islice((c for c in range(self._next_free, self.max_cluster + 1) if self.get_fat(c) == 0), count))
        if len(free) != count:
            raise DiskError("insufficient free FAT clusters")
        if free:
            self._next_free = free[-1] + 1
        for index, c in enumerate(free):
            self.set_fat(c, free[index + 1] if index + 1 < len(free) else self.eoc)
            self.write(self.cluster_offset(c), bytes(self.cluster_bytes))
        return free

    def replace(self, path: str, content: bytes, allocation_policy: str = "preserve-chain") -> None:
        entry = self.find(path)
        if entry["is_directory"]:
            raise DiskError("use file operations only for regular files")
        if len(content) > 0xFFFFFFFF:
            raise DiskError("FAT file size exceeds its 32-bit field")
        if content == self.contents(entry) and (content or not entry["clusters"]):
            return
        chain = list(entry["clusters"])
        needed = (len(content) + self.cluster_bytes - 1) // self.cluster_bytes
        if allocation_policy == "preserve-chain":
            if not content and chain:
                raise DiskError("empty replacement requires resize-chain to release allocated clusters")
            if needed > len(chain):
                raise DiskError(
                    "growth needs extra clusters; confirm resize-chain after checking native sector dependencies"
                )
        elif allocation_policy == "resize-chain":
            if needed > len(chain):
                extra = self.allocate(needed - len(chain))
                if chain:
                    self.set_fat(chain[-1], extra[0])
                chain.extend(extra)
            elif needed < len(chain):
                for c in chain[needed:]:
                    self.set_fat(c, 0)
                chain = chain[:needed]
                if chain:
                    self.set_fat(chain[-1], self.eoc)
        else:
            raise DiskError("unknown allocation policy")
        for index, cluster in enumerate(chain):
            chunk = content[index * self.cluster_bytes : (index + 1) * self.cluster_bytes]
            self.write(self.cluster_offset(cluster), chunk.ljust(self.cluster_bytes, b"\0"))
        self.write(entry["offset"] + 26, struct.pack("<HI", chain[0] if chain else 0, len(content)))
        key = tuple(p.casefold() for p in entry["parts"])
        entry.update(
            clusters=chain,
            start_cluster=chain[0] if chain else 0,
            size=len(content),
            raw_hex=self.data[entry["offset"] : entry["offset"] + 32].hex(),
        )
        self.owners.update(dict.fromkeys(chain, key))

    def delete(self, path: str) -> None:
        entry = self.find(path)
        if entry["is_directory"]:
            raise DiskError("directory deletion/rename needs an explicit project adapter")
        for c in entry["clusters"]:
            self.set_fat(c, 0)
        for pos in [*entry["lfn_offsets"], entry["offset"]]:
            self.write(pos, b"\xe5")
        key = tuple(p.casefold() for p in entry["parts"])
        del self.entries[key]
        self._slot_cursor[key[:-1]] = 0

    def free_slot(self, parent: tuple[str, ...]) -> int:
        if parent not in self.directories:
            raise DiskError("parent directory is absent; declare mkdir first")
        chain = self.directories[parent]
        if parent not in self._slot_cache:
            self._slot_cache[parent] = self.slots(chain)
        slots = self._slot_cache[parent]
        for index in range(self._slot_cursor.get(parent, 0), len(slots)):
            pos = slots[index]
            if self.data[pos] in (0, 0xE5):
                if self.data[pos] == 0 and index + 1 < len(slots):
                    self.write(slots[index + 1], b"\0")
                self._slot_cursor[parent] = index + 1
                return pos
        if chain is None:
            raise DiskError("FAT12/16 fixed root directory is full")
        new = self.allocate(1)[0]
        self.set_fat(chain[-1], new)
        chain.append(new)
        self.owners[new] = parent
        self._slot_cursor[parent] = len(slots) + 1
        slots.extend(self.slots([new]))
        return self.cluster_offset(new)

    def add(self, path: str, content: bytes | None = None, directory: bool = False) -> None:
        parts = components(path)
        parent = tuple(p.casefold() for p in parts[:-1])
        key = tuple(p.casefold() for p in parts)
        if key in self.entries:
            raise DiskError("addition collides with existing entry")
        encoded = encode_short_name(parts[-1], self.encoding)
        slot = self.free_slot(parent)
        payload = b"" if directory else content
        if not isinstance(payload, bytes) or len(payload) > 0xFFFFFFFF:
            raise DiskError("new file content must fit the FAT size field")
        chain = self.allocate(1 if directory else math.ceil(len(payload) / self.cluster_bytes))
        raw = bytearray(32)
        raw[:11] = encoded
        raw[11] = 0x10 if directory else 0x20
        # Deterministic new entries use 1980-01-01 00:00:00; existing metadata stays untouched.
        struct.pack_into("<H", raw, 24, 0x21)
        struct.pack_into("<HI", raw, 26, chain[0] if chain else 0, 0 if directory else len(payload))
        self.write(slot, raw)
        if directory:
            parent_chain = self.directories[parent]
            parent_cluster = parent_chain[0] if parent_chain else 0
            for index, (name, target) in enumerate(((b".          ", chain[0]), (b"..         ", parent_cluster))):
                dot = bytearray(raw)
                dot[:11] = name
                struct.pack_into("<H", dot, 26, target)
                self.write(self.cluster_offset(chain[0]) + index * 32, dot)
        else:
            for index, cluster in enumerate(chain):
                self.write(
                    self.cluster_offset(cluster), payload[index * self.cluster_bytes : (index + 1) * self.cluster_bytes]
                )
        self.entries[key] = {
            "id": f"entry-{slot:08x}",
            "path": "/".join(parts),
            "parts": parts,
            "offset": slot,
            "raw_hex": raw.hex(),
            "attributes": raw[11],
            "size": len(payload),
            "start_cluster": chain[0] if chain else 0,
            "clusters": chain,
            "is_directory": directory,
            "lfn_offsets": [],
        }
        self.owners.update(dict.fromkeys(chain, key))
        if directory:
            self.directories[key] = chain
