# SPDX-License-Identifier: GPL-2.0-only
"""Independent synthetic oracles for the strict C++26 build. No engine files are needed."""
from pathlib import Path
import random
import struct
import sys
import unittest


def check(module):
    case = unittest.TestCase()
    parse = module.engine_boundaries
    case.assertEqual(module.ENGINE_FIELDS, ("offset", "length", "kind", "opcode", "target"))
    case.assertEqual({p["id"] for p in module.engine_catalog()},
                     {"nsg", "adl98", "pssr", "adv98v", "adviz3", "cinema", "yj"})

    def compare(engine, chunks, prefix=b""):
        blob = prefix + b"".join(chunks)
        rows = parse(engine, blob, len(prefix))
        case.assertEqual(len(rows), len(chunks))
        offset = len(prefix)
        for row, chunk in zip(rows, chunks, strict=True):
            case.assertEqual(tuple(row), module.ENGINE_FIELDS)
            case.assertEqual((row["offset"], row["length"]), (offset, len(chunk)))
            offset += len(chunk)
        return rows

    rng = random.Random(98)
    for count in (1, 2, 32, 127):
        yj, adviz, mes = [], [], []
        for i in range(count):
            payload = rng.randbytes(1 + i % 83).replace(b"\xff", b"!") + b"\xff"
            yj.append(struct.pack("<BBBH", i, i % 7 + 1, 0, len(payload)) + payload)
            adviz.append(b"\x58" + b"A"*i + b"\0")
            adviz.append(b"\x10\xc2\x01\x80\x01\x00" + struct.pack("<H", i))
            mes.extend([b"\x81\x6f", b"\x81\x70", b"\x81\x90", b"\x81\x97", b"\x82\xa0",
                        b"\x21" + b"Z"*i + b"\0", b"\x2d", b"\xb4\x81\x22", b"\xd0Se"])
        compare("yj", [*yj, b"\xff"])
        rows = compare("adviz3", [*adviz, b"\xff"])
        case.assertEqual([r["target"] for r in rows[1::2]], list(range(count)))
        rows = compare("adv98v", mes)
        case.assertEqual([row["kind"] for row in rows[:5]], ["control"]*4 + ["sjis_pair"])
        entry = struct.pack(">H", 2 + 2*count)
        rows = compare("adl98", [entry, *(struct.pack(">H", i) for i in range(count)), bytes(count)])
        case.assertEqual([r["target"] for r in rows[1:-1]], list(range(2 + 2*count, 2 + 3*count)))
        chunk = struct.pack("<5H", 0x3a if count % 2 else 0x4f, 7, count+10, 3, count+13) + b"x\0\0"
        case.assertEqual(compare("nsg", [chunk], bytes(count))[0]["target"], count+13)

    compare("adviz3", [b"\x82\x01", b"\x70\x80\0\0\x82\0", b"\x34\x35", b"\x6c\x82\xff\x82\0"])
    compare("adv98v", [b"\xb2\x40", b"\xb5\x29\0\0!", b'\xb6"a"', b"\xb6z\x28\0", b"\xff\xfe"])
    compare("cinema", [bytes(11) + b"\1\1\1\1\0", *([b"X\0"]*8), b"-", b"\x02N\0A\0", bytes(10), bytes(2),
                       b"\x01\0\0hello\0", b"\x02\x01x\0!\0", b"\x03\0\0", b"\x04hi\0", b"\0"])
    compare("pssr", [b"\x01\x03\0", b"\x01\x7a\0", b"\xf1\0\0", b"\xcbxyz\0", b"\xa3XY\0"])
    compare("pssr", [b"\1\1\0", b"\x51a\0"])
    for engine, data in [
        ("invalid", b""), ("pssr", b"\x01\x01\0\x79\0"), ("pssr", b"\x01\x01\0\xf1\0\0"),
        ("pssr", b"\x01\x01\0\x02\0"), ("cinema", bytes(24) + b"\x05"),
        ("adviz3", b"\x34"), ("adviz3", b"\x58abc"), ("adviz3", b"\x6c\x84\0"),
        ("adv98v", b"\x21X"), ("adv98v", b"\x81"), ("adv98v", b"\xb4\0"),
        ("yj", b"\xff\0"), ("yj", b"\x01\x01\0\x01\x02"), ("yj", b"\x01\x02\0\x01\0x"),
        ("nsg", b"\x3a\0\0\0\x0a\0\x03\0\x0c\0x\0"), ("adl98", b"\0\x04\0\x01x")]:
        case.assertRaises(ValueError, parse, engine, data)
    case.assertRaises(ValueError, parse, "nsg", b"", 1)
    case.assertRaises(ValueError, parse, "yj", b"\xff", 1)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    import _pc98_native
    check(_pc98_native)
