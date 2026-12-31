# SPDX-License-Identifier: GPL-2.0-only
"""Anex86/NP2 linear HDI/FDI containers and bounded PC-98 IPL1 volumes."""

import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path


class DiskError(ValueError):
    pass


def sha(data: bytes | bytearray) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Image:
    raw: bytes
    format: str
    header_size: int
    disk_size: int
    sector_size: int
    sectors: int
    heads: int
    cylinders: int
    declared_size: int

    @property
    def disk(self):
        return self.raw[self.header_size : self.header_size + self.disk_size]

    @property
    def header(self):
        return self.raw[: self.header_size]

    @property
    def trailer(self):
        return self.raw[self.header_size + self.disk_size :]

    def info(self):
        return {
            "format": "anex86-" + self.format,
            "image_sha256": sha(self.raw),
            "image_bytes": len(self.raw),
            "header_bytes": self.header_size,
            "disk_bytes": self.disk_size,
            "trailer_bytes": len(self.trailer),
            "header_sha256": sha(self.header),
            "disk_sha256": sha(self.disk),
            "trailer_sha256": sha(self.trailer),
            "sector_bytes": self.sector_size,
            "sectors_per_track": self.sectors,
            "heads": self.heads,
            "cylinders": self.cylinders,
            "declared_size": self.declared_size,
            "size_convention": "payload" if self.declared_size == self.disk_size else "header-and-payload",
        }


def parse_image(raw, format):
    if format not in ("hdi", "fdi") or len(raw) < 32:
        raise DiskError("expected an explicitly identified Anex86 HDI/FDI header")
    _, _, header, declared, sector, sectors, heads, cylinders = struct.unpack_from("<8I", raw)
    if sector not in (256, 512, 1024) or header < 32 or header % sector:
        raise DiskError("unsupported header/physical-sector size; this is not a general FDI-track decoder")
    if not sectors or not heads or not cylinders:
        raise DiskError("zero disk geometry")
    size = sector * sectors * heads * cylinders
    if header + size > len(raw):
        raise DiskError("truncated image or geometry exceeds the file")
    if declared not in (size, header + size):
        raise DiskError("declared size disagrees with geometry; use a project-specific format adapter")
    return Image(bytes(raw), format, header, size, sector, sectors, heads, cylinders, declared)


def read_image(path, format="auto", max_image_bytes=512 * 1024 * 1024):
    path = Path(path)
    if not path.is_file():
        raise DiskError("use a regular image file, not a device or directory")
    if max_image_bytes < 32 or path.stat().st_size > max_image_bytes:
        raise DiskError("image exceeds max_image_bytes")
    if format == "auto":
        format = path.suffix.lower().lstrip(".")
    return parse_image(path.read_bytes(), format)


def partitions(image):
    disk = image.disk
    if disk[4:8] != b"IPL1":
        return []
    result = []
    ss = image.sector_size
    for slot in range(min(16, ss // 32)):
        raw = disk[ss + slot * 32 : ss + (slot + 1) * 32]
        if len(raw) != 32:
            raise DiskError("truncated IPL1 table")
        if raw[:2] == b"\0\0" and raw[4:16] == bytes(12):
            continue
        start_s, start_h, start_c = struct.unpack_from("<BBH", raw, 8)
        end_s, end_h, end_c = struct.unpack_from("<BBH", raw, 12)
        if start_s >= image.sectors or start_h >= image.heads or start_c >= image.cylinders:
            raise DiskError(f"IPL1 slot {slot}: start CHS outside geometry")
        start = ((start_c * image.heads + start_h) * image.sectors + start_s) * ss
        if start < 2 * ss:
            raise DiskError(f"IPL1 slot {slot}: volume overlaps boot/table sectors")
        ends = {}
        if end_h < image.heads and end_s < image.sectors and end_c < image.cylinders:
            ends["chs-inclusive"] = ((end_c * image.heads + end_h) * image.sectors + end_s + 1) * ss
        if end_h == end_s == 0:
            ends["cylinder-exclusive"] = end_c * image.heads * image.sectors * ss
            ends["cylinder-inclusive"] = (end_c + 1) * image.heads * image.sectors * ss
        ends = {mode: end for mode, end in ends.items() if start < end <= image.disk_size}
        if not ends:
            raise DiskError(f"IPL1 slot {slot}: unsupported/out-of-range end CHS")
        result.append(
            {
                "index": slot,
                "mid": raw[0],
                "sid": raw[1],
                "raw_hex": raw.hex(),
                "name": raw[16:32].rstrip(b"\0 ").decode("cp932", errors="replace"),
                "start_chs": [start_c, start_h, start_s],
                "end_chs": [end_c, end_h, end_s],
                "offset": start,
                "end_candidates": ends,
            }
        )
    starts = [entry["offset"] for entry in result]
    if len(starts) != len(set(starts)):
        raise DiskError("IPL1 partitions share a start; explicit project mapping is required")
    for entry in result:
        following = min((p for p in starts if p > entry["offset"]), default=image.disk_size)
        entry["next_start_bound"] = following
        entry["end_candidates"] = {mode: min(end, following) for mode, end in entry["end_candidates"].items()}
    return result


def fat_volume_bytes(disk, offset):
    if offset < 0 or offset + 36 > len(disk):
        raise DiskError("missing FAT BPB")
    bps = struct.unpack_from("<H", disk, offset + 11)[0]
    total16 = struct.unpack_from("<H", disk, offset + 19)[0]
    total = total16 or struct.unpack_from("<I", disk, offset + 32)[0]
    if bps not in (256, 512, 1024, 2048, 4096) or not total:
        raise DiskError("unsupported FAT BPB; recover the filesystem/loader before extracting files")
    return bps * total


def select_volume(image, partition_index=None, partition_end_mode="auto", volume_offset=None, volume_size=None):
    """Offsets and limits are payload-relative bytes, never guessed IBM CHS."""
    if partition_end_mode not in ("auto", "chs-inclusive", "cylinder-inclusive", "cylinder-exclusive"):
        raise DiskError("unsupported partition end mode")
    if volume_offset is not None or volume_size is not None:
        if partition_index is not None or volume_offset is None or volume_size is None:
            raise DiskError("explicit volume requires both offset/size and no partition index")
        if volume_offset < 0 or volume_size <= 0 or volume_offset + volume_size > image.disk_size:
            raise DiskError("explicit volume leaves the disk payload")
        if image.disk[4:8] == b"IPL1":
            table = partitions(image)
            if volume_offset < 2 * image.sector_size or any(
                volume_offset < p["offset"] < volume_offset + volume_size for p in table
            ):
                raise DiskError("explicit volume overlaps IPL1 metadata or another partition start")
        return {"kind": "explicit", "offset": volume_offset, "bytes": volume_size}
    table = partitions(image)
    if image.disk[4:8] == b"IPL1":
        if partition_index is None:
            if len(table) != 1:
                raise DiskError("select an IPL1 table slot explicitly; do not guess among partitions")
            entry = table[0]
        else:
            entry = next((p for p in table if p["index"] == partition_index), None)
            if entry is None:
                raise DiskError("IPL1 table slot is absent")
        ends = entry["end_candidates"]
        if partition_end_mode == "auto":
            end = min(ends.values())
            needed = entry["offset"] + fat_volume_bytes(image.disk, entry["offset"])
            if needed > end:
                raise DiskError("ambiguous IPL1 end convention: confirm partition_end_mode from project evidence")
        else:
            if partition_end_mode not in ends:
                raise DiskError("selected end convention is incompatible with the recorded CHS/geometry")
            end = ends[partition_end_mode]
        return {
            "kind": "ipl1",
            "index": entry["index"],
            "offset": entry["offset"],
            "bytes": end - entry["offset"],
            "partition_end_mode": partition_end_mode,
            "raw_entry_hex": entry["raw_hex"],
        }
    if partition_index is not None:
        raise DiskError("no supported IPL1 table; provide an evidenced explicit volume offset/size")
    return {"kind": "unpartitioned", "offset": 0, "bytes": image.disk_size}
