# SPDX-License-Identifier: GPL-2.0-only
"""Original synthetic FAT images, assembled without using the production writer."""

import struct


def checksum(name):
    value = 0
    for byte in name:
        value = ((value >> 1) | ((value & 1) * 128)) + byte
        value &= 255
    return value


def fat_image(
    kind="fdi", bits=12, logical=512, physical=None, partitioned=None, declared_includes_header=False, cluster_sectors=1
):
    physical = physical or logical
    partitioned = kind == "hdi" if partitioned is None else partitioned
    if bits == 16:
        cylinders, heads, sectors = 80, 2, 64
        cylinders *= cluster_sectors
    else:
        cylinders, heads, sectors = (80, 2, 18) if physical == 512 else (77, 2, 8)
    disk_bytes = cylinders * heads * sectors * physical
    start = heads * sectors * physical if partitioned else 0
    total = (disk_bytes - start) // logical
    root_count = 64
    spf = ((total // cluster_sectors + 2) * bits + 8 * logical - 1) // (8 * logical)
    root_sectors = (root_count * 32 + logical - 1) // logical
    fat_start = start + logical
    root_start = fat_start + 2 * spf * logical
    data_start = root_start + root_sectors * logical
    disk = bytearray([0x73]) * disk_bytes
    disk[start : start + logical] = bytes(logical)
    disk[start : start + 3] = b"\xeb\x3c\x90"
    disk[start + 3 : start + 11] = b"TESTPC98"
    struct.pack_into(
        "<HBHBHHBHHHII",
        disk,
        start + 11,
        logical,
        cluster_sectors,
        1,
        2,
        root_count,
        total if total <= 0xFFFF else 0,
        0xF8 if partitioned else 0xF0,
        spf,
        sectors,
        heads,
        0,
        total if total > 0xFFFF else 0,
    )
    if logical >= 512:
        disk[start + 510 : start + 512] = b"\x55\xaa"
    disk[start + logical - 2 : start + logical] = b"\x55\xaa"
    fat = bytearray(spf * logical)

    def set_fat(index, value):
        if bits == 16:
            struct.pack_into("<H", fat, index * 2, value)
        else:
            pos = index * 3 // 2
            value16 = fat[pos] + fat[pos + 1] * 256
            if index % 2:
                value16 = (value16 & 15) + value * 16
            else:
                value16 = (value16 & 0xF000) + value
            fat[pos : pos + 2] = value16.to_bytes(2, "little")

    end = (1 << bits) - 1
    set_fat(0, (end & ~255) | (0xF8 if partitioned else 0xF0))
    set_fat(1, end)
    for index, value in {2: 4, 3: end, 4: end, 5: end, 6: end, 7: end}.items():
        set_fat(index, value)
    disk[fat_start : fat_start + len(fat)] = fat
    disk[fat_start + len(fat) : fat_start + 2 * len(fat)] = fat
    disk[root_start : root_start + root_sectors * logical] = bytes(root_sectors * logical)

    def entry(name, cluster, length, attr=0x20):
        record = bytearray(32)
        record[:11] = name
        record[11] = attr
        struct.pack_into("<HHHI", record, 22, 0x1234, 0x5678, cluster, length)
        return record

    cluster_bytes = logical * cluster_sectors
    hello = b"A" * cluster_bytes + b"second!"
    japanese_name = "日本".encode("cp932").ljust(8, b" ") + b"TXT"
    alias = b"LONGNA~1TXT"
    lfn = bytearray([255]) * 32
    lfn[0] = 0x41
    lfn[11:14] = bytes([0x0F, 0, checksum(alias)])
    lfn[26:28] = b"\0\0"
    unicode_name = "LongName.txt\0".encode("utf-16le")
    for index, pos in enumerate([1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30]):
        lfn[pos : pos + 2] = unicode_name[index * 2 : index * 2 + 2]
    records = [
        entry(b"HELLO   TXT", 2, len(hello)),
        entry(b"EMPTY   DAT", 0, 0),
        entry(b"SUB        ", 3, 0, 0x10),
        lfn,
        entry(alias, 6, 4),
    ]
    for index, record in enumerate(records):
        disk[root_start + index * 32 : root_start + (index + 1) * 32] = record

    def cluster(number):
        return data_start + (number - 2) * cluster_bytes

    disk[cluster(2) : cluster(2) + cluster_bytes] = hello[:cluster_bytes]
    disk[cluster(4) : cluster(4) + 7] = hello[cluster_bytes:]
    disk[cluster(3) : cluster(3) + cluster_bytes] = bytes(cluster_bytes)
    for index, record in enumerate(
        [entry(b".          ", 3, 0, 0x10), entry(b"..         ", 0, 0, 0x10), entry(japanese_name, 5, 6)]
    ):
        disk[cluster(3) + index * 32 : cluster(3) + (index + 1) * 32] = record
    disk[cluster(5) : cluster(5) + 6] = b"JAPANE"
    disk[cluster(6) : cluster(6) + 4] = b"LONG"
    disk[cluster(7) : cluster(7) + 6] = b"ORPHAN"
    if partitioned:
        disk[4:8] = b"IPL1"
        disk[physical : 2 * physical] = bytes(physical)
        part = bytearray(32)
        part[0:2] = b"\xa0\xa1"
        struct.pack_into("<BBH", part, 4, 0, 0, 1)
        struct.pack_into("<BBH", part, 8, 0, 0, 1)
        struct.pack_into("<BBH", part, 12, 0, 0, cylinders)
        part[16:] = b"MS-DOS          "
        disk[physical : physical + 32] = part
    header_size = 4096
    header = bytearray([0xA5]) * header_size
    struct.pack_into(
        "<8I",
        header,
        0,
        0,
        0,
        header_size,
        disk_bytes + (header_size if declared_includes_header else 0),
        physical,
        sectors,
        heads,
        cylinders,
    )
    raw = bytes(header + disk) + b"OPAQUE_TRAILER"
    facts = {
        "kind": kind,
        "bits": bits,
        "logical": logical,
        "physical": physical,
        "start": start,
        "cluster_bytes": cluster_bytes,
        "fat_start": fat_start,
        "fat_bytes": len(fat),
        "root_start": root_start,
        "data_start": data_start,
        "cylinders": cylinders,
        "heads": heads,
        "sectors": sectors,
        "files": {"HELLO.TXT": hello, "EMPTY.DAT": b"", "SUB/日本.TXT": b"JAPANE", "LONGNA~1.TXT": b"LONG"},
    }
    return raw, facts


def corrupt_link(raw, facts, cluster, value, copies=(0, 1)):
    result = bytearray(raw)
    for copy in copies:
        pos = 4096 + facts["fat_start"] + copy * facts["fat_bytes"]
        if facts["bits"] == 16:
            struct.pack_into("<H", result, pos + cluster * 2, value)
        else:
            pos += cluster * 3 // 2
            old = int.from_bytes(result[pos : pos + 2], "little")
            new = (old & 15) | (value << 4) if cluster % 2 else (old & 0xF000) | value
            result[pos : pos + 2] = new.to_bytes(2, "little")
    return bytes(result)
