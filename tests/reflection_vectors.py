# SPDX-License-Identifier: GPL-2.0-only
"""Independent synthetic oracles for the strict C++26 build. No engine files are needed."""

import random
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace


def check(module):
    case = unittest.TestCase()
    case.assertEqual(module.GARBRO_FIELDS, ("name", "offset", "size"))
    directory = [{"size": 1, "offset": 544, "name": "同名.qnt"}, {"name": "同名.qnt", "offset": 800, "size": 1}]
    expected = tuple(SimpleNamespace(**record) for record in directory)
    module.compare_garbro(expected, directory)
    case.assertRaises(ValueError, module.compare_garbro, expected, directory[::-1])
    case.assertRaises(ValueError, module.compare_garbro, expected, directory[:1])
    for field, bad in (("name", "other"), ("size", True), ("offset", 544.0)):
        changed = [{**directory[0], field: bad}, directory[1]]
        case.assertRaisesRegex(ValueError, field, module.compare_garbro, expected, changed)
    parse = module.engine_boundaries
    case.assertEqual(module.ENGINE_FIELDS, ("offset", "length", "kind", "opcode", "target"))
    case.assertEqual(
        {p["id"] for p in module.engine_catalog()},
        {
            "nsg",
            "adl98",
            "pssr",
            "adv98v",
            "adviz3",
            "cinema",
            "yj",
            "ayayo1",
            "ayayo2",
            "ayayo3",
            "ayayo4",
            "ayayo5",
            "cinema-htext",
            "cinema-list",
            "nsg-mdr",
            "nsg-init",
            "nsg-event",
            "nsg-roots",
            "yj-sc",
            "yj-ins",
            "pssr-msd",
            "pssr-staff",
            "adl98-op",
        },
    )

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

    check_scenarios(case, parse, compare)
    rng = random.Random(98)
    for count in (1, 2, 32, 127):
        yj, adviz, mes = [], [], []
        for i in range(count):
            payload = rng.randbytes(1 + i % 83).replace(b"\xff", b"!") + b"\xff"
            yj.append(struct.pack("<BBBH", i, i % 7 + 1, 0, len(payload)) + payload)
            adviz.append(b"\x58" + b"A" * i + b"\0")
            adviz.append(b"\x10\xc2\x01\x80\x01\x00" + struct.pack("<H", i))
            mes.extend(
                [
                    b"\x81\x6f",
                    b"\x81\x70",
                    b"\x81\x90",
                    b"\x81\x97",
                    b"\x82\xa0",
                    b"\x21" + b"Z" * i + b"\0",
                    b"\x2d",
                    b"\xb4\x81\x22",
                    b"\xd0Se",
                ]
            )
        compare("yj", [*yj, b"\xff"])
        rows = compare("adviz3", [*adviz, b"\xff"])
        case.assertEqual([r["target"] for r in rows[1::2]], list(range(count)))
        rows = compare("adv98v", mes)
        case.assertEqual([row["kind"] for row in rows[:5]], ["control"] * 4 + ["sjis_pair"])
        entry = struct.pack(">H", 2 + 2 * count)
        rows = compare("adl98", [entry, *(struct.pack(">H", i) for i in range(count)), bytes(count)])
        case.assertEqual([r["target"] for r in rows[1:-1]], list(range(2 + 2 * count, 2 + 3 * count)))
        chunk = struct.pack("<5H", 0x3A if count % 2 else 0x4F, 7, count + 10, 3, count + 13) + b"x\0\0"
        case.assertEqual(compare("nsg", [chunk], bytes(count))[0]["target"], count + 13)

    compare("adviz3", [b"\x82\x01", b"\x70\x80\0\0\x82\0", b"\x34\x35", b"\x6c\x82\xff\x82\0"])
    compare("adv98v", [b"\xb2\x40", b"\xb5\x29\0\0!", b'\xb6"a"', b"\xb6z\x28\0", b"\xff\xfe"])
    compare(
        "cinema",
        [
            bytes(11) + b"\1\1\1\1\0",
            *([b"X\0"] * 8),
            b"-",
            b"\x02N\0A\0",
            bytes(10),
            bytes(2),
            b"\x01\0\0hello\0",
            b"\x02\x01x\0!\0",
            b"\x03\0\0",
            b"\x04hi\0",
            b"\0",
        ],
    )
    compare("pssr", [b"\x01\x03\0", b"\x01\x7a\0", b"\xf1\0\0", b"\xcbxyz\0", b"\xa3XY\0"])
    compare("pssr", [b"\1\1\0", b"\x51a\0"])
    for engine, data in [
        ("invalid", b""),
        ("pssr", b"\x01\x01\0\x79\0"),
        ("pssr", b"\x01\x01\0\xf1\0\0"),
        ("pssr", b"\x01\x01\0\x02\0"),
        ("cinema", bytes(24) + b"\x05"),
        ("adviz3", b"\x34"),
        ("adviz3", b"\x58abc"),
        ("adviz3", b"\x6c\x84\0"),
        ("adv98v", b"\x21X"),
        ("adv98v", b"\x81"),
        ("adv98v", b"\xb4\0"),
        ("yj", b"\xff\0"),
        ("yj", b"\x01\x01\0\x01\x02"),
        ("yj", b"\x01\x02\0\x01\0x"),
        ("nsg", b"\x3a\0\0\0\x0a\0\x03\0\x0c\0x\0"),
        ("adl98", b"\0\x04\0\x01x"),
    ]:
        case.assertRaises(ValueError, parse, engine, data)
    case.assertRaises(ValueError, parse, "nsg", b"", 1)
    case.assertRaises(ValueError, parse, "yj", b"\xff", 1)


def check_scenarios(case, parse, compare):
    def word(n):
        return struct.pack("<H", n)

    def dword(n):
        return struct.pack("<I", n)

    def block(body):
        return b"\x21" + word(len(body)) + b"\0" + body

    def bits(s):
        return int(s.ljust((len(s) + 7) // 8 * 8, "0"), 2).to_bytes((len(s) + 7) // 8, "big")

    def scenario(tag, body):
        header = bytearray(64)
        header[: len(tag)] = tag
        header[48:50] = word(len(body))
        return bytes(header) + body

    line = word(7) + word(10) + b"ab\0"
    rows = compare("ayayo1", [line, b"\x1a\0\0"])
    case.assertEqual(rows[0]["opcode"], 10)
    for profile, text, jump in [("ayayo2", 0x2F, 0x7C), ("ayayo3", 1, 0x1C)]:
        first = bytes([text]) + word(5) + b"A\0"
        link = bytes([jump]) + word(10) + word(0)
        end = b"\0" + word(13)
        case.assertEqual([r["target"] for r in compare(profile, [first, link, end])], [5, 10, 13])
        case.assertRaises(ValueError, parse, profile, first + link[:3] + word(3) + end)
        case.assertRaises(ValueError, parse, profile, first[:-1] + b"Z" + link + end)
        case.assertRaises(ValueError, parse, profile, b"")
    compare("ayayo3", [b"\x13" + word(8) + b"\1" + word(7) + b"\0a", b"\0" + word(11)])
    choices = b"\x1aA\0B\0\0"
    links = b"\x1b" + dword(4) + dword(20) + b"\0"
    message = b"\7\1\x82\0\0"
    body = choices + links + message
    compare("ayayo4", [block(body)[:4], choices, links, message])
    tree = bits("1" + "0" * 17 + "0" * 16 + "1")
    table = word(2) + word(65) + word(0x8140) + tree + dword(2) + dword(0) + dword(12)
    stream = bits(f"{1:011b}0{2:011b}1")
    for name, header in (("cinema-htext", b""), ("ayayo5", dword(len(table)))):
        data = header + table + stream
        rows = parse(name, data)
        case.assertEqual([z["target"] for z in rows if z["kind"] == "message_index"], [0, 12])
        case.assertEqual(rows[-1]["offset"], len(header) + len(table))
        for bad in (
            data[:-1],
            data + b"\0",
            header + table[:-4] + dword(11) + stream,
            header + table + bits(f"{1:011b}0{1:011b}1"),
            header + table[:6] + bytes(5) + table[11:] + stream,
        ):
            case.assertRaises(ValueError, parse, name, bad)
    compare("cinema-list", [b"A\0", b"\0", b"\x1a"])
    compare("nsg-mdr", [word(1) + b"AB\0", word(3) + b"X\0\0\0", word(7) + word(3), word(4), word(0)])
    cmf = word(8) + word(0x1C) + word(8) + word(0) + word(2) + word(12) + word(3) + word(16) + word(0)
    case.assertEqual(parse("nsg-init", cmf)[1]["target"], 8)
    case.assertEqual(parse("nsg-roots", cmf, 8)[1]["target"], 12)
    case.assertEqual(parse("nsg-event", cmf, 12)[0]["target"], 16)
    for payload in (word(0), word(2) * 3):
        compare("nsg-event", [word(0x69) + payload])
    compare("nsg-event", [word(0x5B) + b"FILE\0"])
    compare("pssr-msd", [b"X\x81\xf0", b"\xf0\r", b"\xf3", b"\r"])
    staff = b"X\r\n" * 53 + b"\r\n" * 90 + b"\x1a"
    case.assertEqual(len(parse("pssr-staff", staff)), 197)
    for name, tag in (("yj-sc", b"AnmScenario V1.0"), ("yj-ins", b"EasyInstall V1.0")):
        record = b"\xaa\x24" + word(8) + b"\0\0A\xff"
        compare(name, [scenario(tag, record)[:64], record])
        case.assertRaises(ValueError, parse, name, scenario(tag, record[:-1] + b"A"))
        case.assertRaises(ValueError, parse, name, scenario(tag, b"\xaa\x24\0\0"))
    chunks = [
        b"\0\4",
        b"\0\0",
        b"\x71\0\0\0\0\xffA\0\1\x12\0",
        b"\x28\0\0",
        b"\x70\x02",
        b"\x91",
        b"\x99" + bytes(5) + b"\0AB\xff",
        b"\xff",
    ]
    adl = compare("adl98-op", chunks)
    case.assertEqual(adl[3]["target"], 4)
    case.assertEqual(adl[-1]["kind"], "unknown")
    for name, data in (
        ("ayayo1", line + line + b"\x1a"),
        ("ayayo1", line),
        ("ayayo3", b"\x01\0\0"),
        ("ayayo4", block(links)),
        ("ayayo4", block(choices + links[:-5] + dword(1) + b"\0")),
        ("ayayo4", block(b"\x05" + b"a" * 1024 + b"\0\0")),
        ("ayayo4", block(b"\x06")),
        ("ayayo5", dword(9) + table + stream),
        ("cinema-list", b"A\0"),
        ("nsg-init", word(4) + word(0x7) + b"A\0"),
        ("nsg-event", word(0x69) + word(1)),
        ("nsg-roots", word(2) + word(1)),
        ("nsg-mdr", word(1) + b"\0" + word(0)),
        ("nsg-mdr", word(3) + word(0)),
        ("pssr-msd", b"\xf2"),
        ("pssr-msd", b"\x82\x7f"),
        ("pssr-staff", staff[:-3] + b"\x1a"),
        ("yj", b"\1\2\0\2\0\xff\xff\xff"),
        ("adl98-op", b"\0\2\xffA"),
        ("adl98-op", b"\0\2\x70\x09\1"),
        ("adl98-op", b"\0\2\xc3\xff\xff\x02"),
    ):
        case.assertRaises(ValueError, parse, name, data)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    import _pc98_native

    check(_pc98_native)
