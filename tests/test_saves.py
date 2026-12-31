# SPDX-License-Identifier: GPL-2.0-only
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zlib import crc32

from test_relocation import DATA, SPEC, SpecAdapter, digest, load_spec, relocate

from pc98_toolkit.errors import AdapterError
from pc98_toolkit.io import atomic_json, sha256_file
from pc98_toolkit.saves import convert_save, migrate


class SaveTests(unittest.TestCase):
    def test_save(self):
        output, report = relocate(SpecAdapter(load_spec(SPEC)), DATA, {7: "LONG"})
        data = b"A\x02\x0c\0\x17\0\x0b\0"
        profile = dict(
            header="41",
            new_header="42",
            size=8,
            fields=[
                dict(pointer={"offset": 2, "width": 2}, count_offset=1, max_count=2),
                dict(pointer={"offset": 6, "width": 2}, return_after=True),
            ],
            source_sha256=digest(DATA),
            output_sha256=digest(output),
        )
        expected = b"B\x02\x0e\0\x19\0\x0d\0"
        self.assertEqual(convert_save(data, profile, report), expected)
        for broken in (b"B" + data[1:], b"A\x03" + data[2:], data[:-1], data[:-2] + b"\x08\0"):
            with self.assertRaises(AdapterError):
                convert_save(broken, profile, report)
        profile.update(crc32_tail=True, size=12)
        original = data + crc32(data).to_bytes(4, "little")
        self.assertEqual(convert_save(original, profile, report), expected + crc32(expected).to_bytes(4, "little"))
        with TemporaryDirectory() as d:
            root = Path(d)
            in1 = root / "a.sav"
            in1.write_bytes(original)
            in2 = root / "b.sav"
            in2.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            out = root / "result"
            table = root / "map.json"
            atomic_json(table, report)
            plan = root / "save.json"
            atomic_json(
                plan,
                dict(profile=profile, saves=["a.sav", "b.sav"], relocation=table.name, map_sha256=sha256_file(table)),
            )
            with self.assertRaisesRegex(ValueError, "CRC"):
                migrate(plan, out)
            self.assertFalse(out.exists())
            in2.write_bytes(original)
            self.assertEqual(len(migrate(plan, out)["saves"]), 2)
            self.assertEqual(in1.read_bytes(), original)
            self.assertEqual((out / "saves/a.sav").read_bytes()[:8], expected)
