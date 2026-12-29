# SPDX-License-Identifier: GPL-2.0-only
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.disc import tracks, lba, edc, raw_payload, extract_iso, inspect_raw
from pc98_toolkit.cd_image import build_iso


def mode_one(index, payload):
    t = index + 150
    msf = bytes(int(str(x), 16) for x in (t // 4500, t // 75 % 60, t % 75))
    head = b"\0" + b"\xff" * 10 + b"\0" + msf + b"\1" + payload
    return head + edc(head).to_bytes(4, "little") + bytes(284)


class Discs(unittest.TestCase):
    def test_edc(self):
        self.assertEqual(edc(b"123456789"), 0x6EC2EDC4)
        self.assertEqual(edc(b""), 0)
        expected = 0
        data = bytes(range(256)) * 8 + bytes(16)
        for value in data:
            expected ^= value
            for _ in range(8):
                expected = (expected >> 1) ^ (0xD8018001 if expected & 1 else 0)
        self.assertEqual(edc(data), expected)

    def test_iso(self):
        files = {"A/B/C.DAT": b"abcd" * 1700, "Z.DAT": b""}
        files.update({f"A/{n}.BIN": bytes(n) for n in range(120)})
        iso = build_iso(files)
        self.assertEqual(extract_iso(iso), files)
        self.assertEqual(iso, build_iso(dict(reversed(list(files.items())))))
        with self.assertRaises(ValueError):
            extract_iso(iso, max_bytes=2)
        for offset in (16 * 2048 + 80, 20 * 2048 + 32, 20 * 2048 + 34 + 34 + 25):
            broken = bytearray(iso)
            broken[offset] ^= 128
            with self.assertRaises(ValueError):
                extract_iso(bytes(broken))
        for invalid in ("../A.BIN", "A.Long", "BAD/Aux.txt"):
            with self.assertRaises(ValueError):
                build_iso({invalid: b""})

    def test_directory_order(self):
        files = {name: b"!" for name in ("VOICE.DAT", "VOICE/M.BIN", "VOICE.C", "VOICE0.A", "VOI.X")}
        iso = build_iso(files)
        root = iso[20 * 2048:21 * 2048]
        pos = 68
        names = []
        while root[pos]:
            names.append(root[pos + 33:pos + 33 + root[pos + 32]])
            pos += root[pos]
        self.assertEqual(names, [b"VOI.X;1", b"VOICE", b"VOICE.C;1", b"VOICE.DAT;1", b"VOICE0.A;1"])
        self.assertEqual(extract_iso(iso), files)

    def test_mixed(self):
        sheet = 'FILE "A.BIN" BINARY\n TRACK 01 MODE1/2352\n INDEX 01 00:00:00\n TRACK 02 AUDIO\n INDEX 00 00:00:23\n INDEX 01 00:00:25'
        ccd = "[CloneCD]\nVersion=3\n[TRACK 1]\nMODE=1\nINDEX 1=0\n[TRACK 2]\nMODE=0\nINDEX 0=23\nINDEX 1=25"
        iso = build_iso({"A.DAT": b"small"})
        raw = b"".join(mode_one(i, iso[2048 * i : 2048 * (i + 1)]) for i in range(22)) + bytes(4 * 2352)
        raw = raw[: 22 * 2352] + mode_one(22, bytes(2048)) + bytes(3 * 2352)
        self.assertEqual(tracks(ccd, 26), tracks(sheet, 26))
        a = inspect_raw(raw, sheet)
        self.assertEqual(a["tracks"], inspect_raw(raw, ccd, bytes(26 * 96))["tracks"])
        self.assertIn("A.DAT", a["tracks"][0]["files"])
        with self.assertRaisesRegex(ValueError, "EDC"):
            raw_payload(raw[:32] + b"!" + raw[33:2352], 0)
        for bad in ("bad", "00:60:00", "00:00:75"):
            with self.assertRaises(ValueError):
                lba(bad)
