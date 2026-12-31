# SPDX-License-Identifier: GPL-2.0-only
import struct
import unittest

from test_coverage_runtime_x86 import plan, x86
from test_ne_tools import fixture as ne

from pc98_toolkit.errors import ToolkitError


class ProbeAddresses(unittest.TestCase):
    def test_interrupt_addresses(self):
        code = bytes.fromhex("90 cd10 f4")
        for kind, data, entry, cs, ip, linear in (
            ("com", code, None, 0x1000, 257, 0x10101),
            ("ne", ne(links={0: code}), [1, 0], 8, 1, 0x10001),
        ):
            cfg = plan(data, kind, entry=entry, interrupts={"16": 1}, watch={str(linear): "trigger"})
            events = x86.execute(data, cfg)["events"]
            self.assertEqual([e["kind"] for e in events], ["state", "interrupt"])
            for event in events:
                self.assertEqual((event["runtime_cs"], event["runtime_ip"], event["runtime_address"]), (cs, ip, linear))

    def test_large_image_calls_stub_above_16_mib(self):
        raw = bytearray(ne(records=[(3, 1, 1, 1, 37)], links={0: bytes.fromhex("9a ffff 0000 f4")}))
        struct.pack_into("<H", raw, 0x80 + 28, 254)
        struct.pack_into("<H", raw, 0x80 + 34, len(raw) - 0x80)
        raw.extend(raw[0xD0:0xE0] + struct.pack("<4H", 0, 16, 1, 16) * 252)
        cfg = plan(raw, "ne", entry=[1, 0], imports={"USER#37": [12, 0]}, expect={"ax": 12})
        result = x86.execute(raw, cfg)
        self.assertTrue(result["ok"], result)
        stub = result["events"][0]
        self.assertEqual((stub["runtime_cs"], stub["runtime_ip"], stub["runtime_address"]), (2048, 0, 0x1000000))
        x86.load(raw, dict(cfg, memory={"0x100ffff": "01"}))
        with self.assertRaises(ValueError):
            x86.load(raw, dict(cfg, memory={"0x100ffff": "0102"}))
        with self.assertRaises(ToolkitError):
            x86.descriptor(0xFFFF0001, True)
