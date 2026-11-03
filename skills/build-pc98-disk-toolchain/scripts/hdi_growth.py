# SPDX-License-Identifier: GPL-2.0-only
"""Plan FAT allocations and grow a terminal HDI volume without renumbering clusters."""
from collections import Counter
import struct

from disk_formats import DiskError, parse_image, partitions, select_volume, sha
from fat_volume import FatVolume, components, encode_short_name, u16


def ceil_div(value, unit):
    return (value + unit - 1) // unit


def allocation_requirements(fs, replacements, additions, mkdir, delete):
    """Account for released chains, LFN slots, new directories and directory growth."""
    delta = 0
    deleted_slots = set()
    for name in delete:
        entry = fs.find(name)
        if entry["is_directory"]:
            raise DiskError("directory deletion requires a project adapter")
        delta -= len(entry["clusters"])
        deleted_slots.update([entry["offset"], *entry["lfn_offsets"]])
    for name, content in replacements:
        delta += ceil_div(len(content), fs.cluster_bytes) - len(fs.find(name)["clusters"])
    delta += sum(ceil_div(len(content), fs.cluster_bytes) for _, content in additions)
    new_dirs = {tuple(p.casefold() for p in components(name)) for name in mkdir}
    if new_dirs & fs.entries.keys():
        raise DiskError("mkdir targets an existing file/directory")
    delta += len(new_dirs)
    children: Counter[tuple[str, ...]] = Counter()
    for name in [*mkdir, *(name for name, _ in additions)]:
        parts = components(name)
        encode_short_name(parts[-1], fs.encoding)
        parent = tuple(p.casefold() for p in parts[:-1])
        if parent not in fs.directories and parent not in new_dirs:
            raise DiskError("parent directory is absent; declare mkdir first")
        children[parent] += 1
    root_count = fs.root_count
    for parent, count in children.items():
        if parent in new_dirs:
            free = fs.cluster_bytes // 32 - 2  # . and ..
        else:
            free, ended = 0, False
            for pos in fs.slots(fs.directories[parent]):
                ended = ended or fs.data[pos] == 0
                free += ended or fs.data[pos] == 0xE5 or pos in deleted_slots
        extra = max(0, count - free)
        if parent:
            delta += ceil_div(extra, fs.cluster_bytes // 32)
        elif extra:
            root_count = ceil_div(fs.root_count + extra, fs.bps // 32) * (fs.bps // 32)
    if root_count > 0xFFFF:
        raise DiskError("required root directory exceeds the FAT12/16 BPB field")
    free_clusters = fs.info()["free_clusters"]
    extra_clusters = max(0, delta - free_clusters)
    usable_required = fs.max_cluster - 1 + extra_clusters
    return {"net_cluster_change": delta, "available_clusters": free_clusters,
            "extra_clusters": extra_clusters, "required_usable_clusters": usable_required,
            "root_entries": root_count, "needs_growth": bool(extra_clusters or root_count != fs.root_count)}


def terminal_mode(image, fs):
    if image.format != "hdi":
        raise DiskError("grow-hdi only supports HDI; FDI geometry stays fixed")
    if fs.offset + fs.limit != image.disk_size:
        raise DiskError("automatic growth requires a volume ending at the HDI boundary; other partitions/gaps are not moved")
    if fs.region["kind"] == "unpartitioned":
        return None
    if fs.region["kind"] != "ipl1":
        raise DiskError("explicit/custom volume boundaries require a project growth adapter")
    table = partitions(image)
    entry = next(p for p in table if p["index"] == fs.region["index"])
    if any(p["offset"] > fs.offset for p in table):
        raise DiskError("only the last IPL1 partition can grow; other partitions are not moved")
    mode = fs.region["partition_end_mode"]
    if mode == "auto":
        if len(entry["end_candidates"]) != 1:
            raise DiskError("confirm partition_end_mode before changing an ambiguous IPL1 end CHS")
        mode = next(iter(entry["end_candidates"]))
    if entry["end_candidates"].get(mode) != image.disk_size:
        raise DiskError("selected IPL1 end does not reach the HDI boundary")
    return mode


def write_fat_value(fat, bits, cluster, value):
    pos = cluster * 3 // 2 if bits == 12 else cluster * 2
    old = u16(fat, pos)
    word = ((old & 15) | value << 4) if cluster & 1 else ((old & 0xF000) | value)
    struct.pack_into("<H", fat, pos, word if bits == 12 else value)


def grow_to_fit(image, fs, requirements, max_image_bytes):
    """Return a verified new container and an explicit layout-change report, or None."""
    if not requirements["needs_growth"]:
        return None
    mode = terminal_mode(image, fs)
    required = requirements["required_usable_clusters"]
    if required > fs.reserved_value - 2:
        raise DiskError(f"growth exceeds FAT{fs.bits} usable cluster range; use a larger verified template, not an implicit FAT conversion")
    root_count = requirements["root_entries"]
    root_sectors = ceil_div(root_count * 32, fs.bps)
    reserved_bytes = fs.fat_start - fs.offset
    old_cluster_end = fs.data_start + fs.cluster_count * fs.cluster_bytes
    tail = image.disk[old_cluster_end:]
    remainder_sectors = (fs.offset + fs.total_bytes - old_cluster_end) // fs.bps
    cylinder_bytes = image.sector_size * image.sectors * image.heads
    max_clusters = 4084 if fs.bits == 12 else 65524
    minimum_clusters = max(fs.cluster_count, required)

    def layout(clusters):
        fat_bytes = max(fs.fat_bytes, ceil_div((clusters + 2) * fs.bits, fs.bps * 8) * fs.bps)
        data_start = fs.offset + reserved_bytes + fs.copies * fat_bytes + root_sectors * fs.bps
        return fat_bytes, data_start, data_start + clusters * fs.cluster_bytes + len(tail)

    _, _, needed = layout(minimum_clusters)
    cylinders = max(image.cylinders, ceil_div(needed, cylinder_bytes))
    disk_bytes = cylinders * cylinder_bytes
    output_bytes = image.header_size + disk_bytes + len(image.trailer)
    if output_bytes > max_image_bytes:
        raise DiskError(f"grown HDI needs {output_bytes} bytes, exceeding max_image_bytes={max_image_bytes}")
    if cylinders > 0xFFFF or image.heads > 256 or image.sectors > 256:
        raise DiskError("grown HDI geometry exceeds PC-98 CHS fields")
    # Fill cylinder padding with usable clusters when the original FAT type permits it.
    low, high = minimum_clusters, max_clusters
    while low < high:
        mid = (low + high + 1) // 2
        if layout(mid)[2] <= disk_bytes:
            low = mid
        else:
            high = mid - 1
    clusters = low
    fat_bytes, data_start, preserved_end = layout(clusters)
    root_start = fs.offset + reserved_bytes + fs.copies * fat_bytes
    total = (data_start - fs.offset) // fs.bps + clusters * fs.spc + remainder_sectors
    if total > 0xFFFFFFFF or fat_bytes // fs.bps > 0xFFFF:
        raise DiskError("grown FAT layout exceeds BPB fields")
    old_total16 = u16(image.disk, fs.offset + 19)
    if old_total16 and total > 0xFFFF:
        boot = image.disk[fs.offset:fs.offset + reserved_bytes]
        jump = (2 + struct.unpack_from("<b", boot, 1)[0] if boot[0] == 0xEB else
                3 + struct.unpack_from("<h", boot, 1)[0])
        if jump < 36:
            raise DiskError("boot code overlaps the 32-bit BPB total field; a project boot adapter is required")

    data = bytearray(disk_bytes)
    data[:fs.offset + reserved_bytes] = image.disk[:fs.offset + reserved_bytes]
    relocations = []

    def preserve(label, source, target, length):
        content = image.disk[source:source + length]
        data[target:target + length] = content
        relocations.append({"region": label, "source_offset": source, "target_offset": target,
                            "bytes": length, "sha256": sha(content)})

    fat = bytearray(fat_bytes)
    fat[:fs.fat_bytes] = image.disk[fs.fat_start:fs.fat_start + fs.fat_bytes]
    # Old FAT padding is not evidence of allocations in the newly added data area.
    for cluster in range(fs.cluster_count + 2, clusters + 2):
        write_fat_value(fat, fs.bits, cluster, 0)
    for copy in range(fs.copies):
        pos = fs.fat_start + copy * fat_bytes
        data[pos:pos + fat_bytes] = fat
    preserve("root-directory", fs.root_start, root_start, fs.data_start - fs.root_start)
    if root_count > fs.root_count:
        data[root_start + fs.root_count * 32:root_start + root_count * 32] = bytes((root_count - fs.root_count) * 32)
        # Newly exposed padding becomes directory slots; only the old declared slots stay immutable.
        relocations[-1]["bytes"] = fs.root_count * 32
        relocations[-1]["sha256"] = sha(image.disk[fs.root_start:fs.root_start + fs.root_count * 32])
    preserve("existing-data-clusters", fs.data_start, data_start, fs.cluster_count * fs.cluster_bytes)
    preserve("volume-tail", old_cluster_end, data_start + clusters * fs.cluster_bytes, len(tail))
    bpb_fields = [17, 22]
    struct.pack_into("<H", data, fs.offset + 17, root_count)
    struct.pack_into("<H", data, fs.offset + 22, fat_bytes // fs.bps)
    if old_total16 and total <= 0xFFFF:
        struct.pack_into("<H", data, fs.offset + 19, total)
        bpb_fields.append(19)
    else:
        struct.pack_into("<H", data, fs.offset + 19, 0)
        struct.pack_into("<I", data, fs.offset + 32, total)
        bpb_fields.extend((19, 32))
    partition_field = None
    if mode:
        partition_field = image.sector_size + fs.region["index"] * 32 + 12
        chs = ((image.sectors - 1, image.heads - 1, cylinders - 1) if mode == "chs-inclusive" else
               (0, 0, cylinders - 1 if mode == "cylinder-inclusive" else cylinders))
        struct.pack_into("<BBH", data, partition_field, *chs)
    header = bytearray(image.header)
    declared = disk_bytes if image.declared_size == image.disk_size else image.header_size + disk_bytes
    if declared > 0xFFFFFFFF:
        raise DiskError("grown HDI exceeds the container size field")
    struct.pack_into("<I", header, 12, declared)
    struct.pack_into("<I", header, 28, cylinders)
    grown = parse_image(bytes(header) + bytes(data) + image.trailer, "hdi")
    region = select_volume(grown, fs.region.get("index"), mode or "auto")
    verified = FatVolume(grown.disk, region, fs.encoding)
    if verified.bits != fs.bits or verified.spc != fs.spc or verified.max_cluster - 1 < required:
        raise DiskError("growth changed FAT type/cluster size or supplied insufficient capacity")
    def identities(volume):
        return {key: (e["raw_hex"], e["clusters"], e["is_directory"]) for key, e in volume.entries.items()}
    if identities(verified) != identities(fs):
        raise DiskError("layout growth changed existing directory metadata/cluster identities")
    if any(verified.get_fat(c) != fs.get_fat(c) for c in range(fs.cluster_count + 2)):
        raise DiskError("layout growth changed original FAT entries")
    for item in relocations:
        if sha(grown.disk[item["target_offset"]:item["target_offset"] + item["bytes"]]) != item["sha256"]:
            raise DiskError("layout relocation did not preserve the original region")
    allowed = [(fs.offset + pos, fs.offset + pos + (4 if pos == 32 else 2)) for pos in bpb_fields]
    if partition_field is not None:
        allowed.append((partition_field, partition_field + 4))
    boundary = 0
    for begin, end in sorted(allowed):
        if grown.disk[boundary:begin] != image.disk[boundary:begin]:
            raise DiskError("unrelated prefix/boot bytes changed during growth")
        boundary = end
    if grown.disk[boundary:fs.fat_start] != image.disk[boundary:fs.fat_start]:
        raise DiskError("reserved boot area changed outside BPB fields")
    return grown, verified, {"changed": True, "requirements": requirements, "old_disk_bytes": image.disk_size,
        "new_disk_bytes": grown.disk_size, "old_volume_bytes": fs.total_bytes, "new_volume_bytes": verified.total_bytes,
        "old_cylinders": image.cylinders, "new_cylinders": cylinders, "fat_type": f"FAT{fs.bits}",
        "old_fat_bytes": fs.fat_bytes, "new_fat_bytes": fat_bytes, "old_root_entries": fs.root_count,
        "new_root_entries": root_count, "cluster_numbers_preserved": True, "partition_end_mode": mode,
        "relocations": relocations, "bpb_field_offsets": bpb_fields, "partition_end_field_offset": partition_field,
        "alignment_padding_bytes": disk_bytes - preserved_end,
        "scope": "Layout preservation before requested file edits; absolute-sector loaders require project-specific validation."}
