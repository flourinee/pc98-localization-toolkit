# SPDX-License-Identifier: GPL-2.0-only
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pc98-runtime"))
from pc98_toolkit.cd_image import build_iso, dual
from pc98_toolkit.disc import edc, extract_iso, inspect_raw, lba, mode1_payloads, raw_payload, tracks
from pc98_toolkit.errors import AdapterError
from pc98_toolkit.io import digest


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

    def test_sector_groups(self):
        # Independent known answer for 00:02:00 and an all-zero payload.
        good = bytes.fromhex("00 ff ff ff ff ff ff ff ff ff ff 00 00 02 00 01") + bytes(2048)
        good += bytes.fromhex("c513682b") + bytes(284)
        self.assertEqual(mode1_payloads(good, 0), bytes(2048))
        self.assertEqual(mode1_payloads(b"", 0), b"")
        with self.assertRaisesRegex(ValueError, "sector"):
            mode1_payloads(good[:-1], 0)
        bad = bytearray(good + bytes(2352))
        bad[2064] ^= 1
        with self.assertRaisesRegex(ValueError, "EDC"):
            mode1_payloads(bytes(bad), 0)
        for index in (74, 4349):
            block = mode_one(index, bytes(2048)) + mode_one(index + 1, b"A" * 2048)
            self.assertEqual(mode1_payloads(block, index), bytes(2048) + b"A" * 2048)

    def test_iso(self):
        files = {"A/B/C.DAT": b"abcd" * 1700, "Z.DAT": b""}
        files.update({f"A/{n}.BIN": bytes(n) for n in range(120)})
        iso = build_iso(files)
        self.assertEqual(extract_iso(iso), files)
        self.assertEqual(iso, build_iso(dict(reversed(list(files.items())))))
        with self.assertRaises(AdapterError):
            extract_iso(iso, max_bytes=2)
        for offset in (16 * 2048 + 80, 20 * 2048 + 32, 20 * 2048 + 34 + 34 + 25):
            broken = bytearray(iso)
            broken[offset] ^= 128
            with self.assertRaises(AdapterError):
                extract_iso(bytes(broken))
        for invalid in ("../A.BIN", "A.Long", "BAD/Aux.txt"):
            with self.assertRaises(AdapterError):
                build_iso({invalid: b""})

    def test_directory_order(self):
        files = {name: b"!" for name in ("VOICE.DAT", "VOICE/M.BIN", "VOICE.C", "VOICE0.A", "VOI.X")}
        iso = build_iso(files)
        root = iso[20 * 2048 : 21 * 2048]
        pos = 68
        names = []
        while root[pos]:
            names.append(root[pos + 33 : pos + 33 + root[pos + 32]])
            pos += root[pos]
        self.assertEqual(names, [b"VOI.X;1", b"VOICE", b"VOICE.C;1", b"VOICE.DAT;1", b"VOICE0.A;1"])
        self.assertEqual(extract_iso(iso), files)

    def test_audio_then_data(self):
        sheet = 'FILE "A.BIN" BINARY\n TRACK 01 AUDIO\n INDEX 01 00:00:00\n TRACK 02 MODE1/2352\n INDEX 01 00:00:10'
        files = {"VOICE/V.DAT": b"nested", "VOICE.DAT": b"top"}
        iso = b""
        raw = b""
        for base, origin in ((0, "track"), (10, "disc")):
            iso = build_iso(files, lbn_base=base)
            pvd = iso[16 * 2048 : 17 * 2048]
            self.assertEqual(pvd[80:88], dual(len(iso) // 2048 + base, 4))
            self.assertEqual(pvd[158:166], dual(20 + base, 4))
            self.assertEqual(int.from_bytes(pvd[140:144], "little"), 18 + base)
            self.assertEqual(int.from_bytes(pvd[148:152], "big"), 19 + base)
            self.assertEqual(int.from_bytes(iso[18 * 2048 + 2 : 18 * 2048 + 6], "little"), 20 + base)
            self.assertEqual(int.from_bytes(iso[19 * 2048 + 2 : 19 * 2048 + 6], "big"), 20 + base)
            self.assertEqual(extract_iso(iso, lbn_base=base), files)
            raw = bytes(10 * 2352) + b"".join(
                mode_one(10 + i // 2048, iso[i : i + 2048]) for i in range(0, len(iso), 2048)
            )
            track = inspect_raw(raw, sheet, lbn_origin=origin)["tracks"][1]
            self.assertEqual(track["files"], {n: digest(data) for n, data in files.items()})
            with self.assertRaises(AdapterError):
                inspect_raw(raw, sheet, lbn_origin="disc" if origin == "track" else "track")
        with self.assertRaises(AdapterError):
            inspect_raw(raw, sheet, lbn_origin="auto")
        for pos in (16 * 2048 + 158, 20 * 2048 + 68 + 2):
            broken = iso[:pos] + dual(9, 4) + iso[pos + 8 :]
            with self.assertRaises(AdapterError):
                extract_iso(broken, lbn_base=10)
        for invalid in (True, -1, 2**32 - 1):
            with self.assertRaises(AdapterError):
                build_iso(files, lbn_base=invalid)
            with self.assertRaises(AdapterError):
                extract_iso(iso, lbn_base=invalid)

    def test_mixed(self):
        sheet = (
            'FILE "A.BIN" BINARY\n TRACK 01 MODE1/2352\n INDEX 01 00:00:00\n'
            " TRACK 02 AUDIO\n INDEX 00 00:00:23\n INDEX 01 00:00:25"
        )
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
            with self.assertRaises(AdapterError):
                lba(bad)
