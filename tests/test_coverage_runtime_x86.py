# SPDX-License-Identifier: GPL-2.0-only
"""Offline code probes use generated, non-game routines only."""

import json
import runpy
import struct
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from typing import Any
from unittest.mock import patch

from helpers import RuntimeCase, audio, dump, make_audio, skill
from test_ne_tools import fixture as ne

x86 = skill("debug-pc98-dosbox-x", "x86_probe")


def plan(data, kind="com", **extra):
    return dict(format=x86.FORMAT, source_sha256=x86.digest(data), kind=kind, **extra)


class ProbeTests(RuntimeCase):
    def test_com_registers_traps_and_limits(self):
        # MOV AX,[0200]; ADD AX,BX; INT 10; ADD AX,1; HLT.
        raw = bytes.fromhex("a10002 01d8 cd10 40 f4")
        options = plan(
            raw,
            registers={"bx": 3},
            memory={"0x10200": "0700"},
            entry=[0x1000, 0x100],
            watch={"0x10105": "draw"},
            interrupts={"16": 40},
            expect={"ax": 41},
        )
        report = x86.execute(raw, options)
        self.assertTrue(report["ok"])
        self.assertEqual([event["name"] for event in report["events"]], ["draw", "int-10"])
        self.assertEqual(report["events"][0]["parameters"]["ax"], 10)
        self.assertEqual(report["registers"]["ax"], 41)
        self.assertEqual(x86.execute(raw, plan(raw))["status"], "unhandled_interrupt")
        for code in ("cd20", "b8004c cd21", "c3"):
            data = bytes.fromhex(code)
            self.assertEqual(x86.execute(data, plan(data))["status"], "dos_exit")
        spin = b"\xeb\xfe"
        short = x86.execute(spin, plan(spin, max_steps=5))
        self.assertFalse(short["ok"])
        self.assertEqual(short["steps"], 5)
        self.assertEqual(
            x86.execute(spin, plan(spin, watch={"0x10100": "spin"}, timeout_ms=10000))["status"], "event_limit"
        )
        with patch("unicorn.Uc.query", return_value=True):
            self.assertEqual(x86.execute(spin, plan(spin, max_steps=1))["status"], "timeout")
        bad = b"\x0f\x0b"
        with self.assertRaisesRegex(ValueError, "execution failed"):
            x86.execute(bad, plan(bad))

    def test_register_and_timer_capture_feeds_audio_verifier(self):
        # Select SSG register 8, send an immediate write, read a simulated clock.
        data = bytes.fromhex("b008 e688 b012 e68a e480 e582 e784 f4")
        ports = {
            "0x88": {"bits": 8},
            "0x8a": {"bits": 8, "selector": 136},
            "128": {"bits": 8, "reads": [0x13]},
            "130": {"bits": 16, "reads": "clock"},
            "132": {"bits": 16},
        }
        command = dict(
            start="volume",
            end="after",
            channel="four",
            kind="ssg",
            software_envelope=False,
            level=11,
            port=138,
            register=8,
        )
        options = plan(
            data,
            ports=ports,
            clock={"start": 100, "step": 5, "hz": 1000},
            watch={"0x10100": "volume", "0x10108": "after"},
            volume_windows=[command],
        )
        report = x86.execute(data, options)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["volume_events"][0]["writes"], [18])
        operations = [e["parameters"] for e in report["events"] if e["kind"] == "port"]
        self.assertEqual([op["value"] for op in operations], [8, 18, 19, 125, 125])
        self.assertEqual(operations[1]["register"], 8)
        _, track = make_audio(self.root, [1, 2, 3])
        evidence = dump(self.root / "driver.json", report)
        track.update(
            ending_evidence={"path": evidence.name, "sha256": audio.sha(evidence)},
            volume_events=report["volume_events"],
        )
        self.assertEqual(audio.audit_track(track, self.root)["status"], "verified")
        command["software_envelope"] = True
        self.assertFalse(x86.execute(data, options)["ok"])
        command["register"] = 9
        silent = x86.execute(data, options)
        self.assertTrue(silent["ok"])
        self.assertEqual(silent["volume_events"][0]["writes"], [])

    def test_invalid_windows_and_unbound_io(self):
        data = bytes.fromhex("b008 e688 b012 e68a f4")
        command = dict(
            start="a", end="b", channel="one", kind="fm", software_envelope=False, level=0, port=138, register=8
        )
        ports = {"136": {"bits": 8}, "138": {"bits": 8, "selector": 136}}
        for labels in (
            {"0x10100": "b", "0x10104": "a"},
            {"0x10100": "a", "0x10104": "a", "0x10108": "b"},
            {"0x10100": "a", "0x10200": "b"},
        ):
            with self.assertRaisesRegex(ValueError, "window"):
                x86.execute(data, plan(data, watch=labels, ports=ports, volume_windows=[command]))
        with self.assertRaisesRegex(ValueError, "undeclared"):
            x86.execute(data, plan(data))
        for spec in ({"12": {"bits": 32}}, {"12": {"bits": 8, "selector": 5}}, {"12": {"bits": 8, "reads": [258]}}):
            with self.assertRaises(ValueError):
                x86.load(data, plan(data, ports=spec))
        bus = x86.PortTrace({"ports": ports}, {})
        with self.assertRaisesRegex(ValueError, "exhausted"):
            bus.access(136, 1, 0)
        with self.assertRaisesRegex(ValueError, "selection"):
            bus.access(138, 1, 0, 3)

    def test_mz_relocates_the_load_module_only(self):
        # MOV AX,1 plus load segment. Header and relocation table are not copied.
        header = b"MZ" + struct.pack("<15H", 36, 1, 1, 2, 0, 0xFFFF, 1, 0xFFFE, 0, 0, 0, 28, 0, 1, 0)
        data = header + bytes.fromhex("b80100f4")
        report = x86.execute(data, plan(data, "mz", expect={"ax": 0x1011}))
        self.assertTrue(report["ok"], report)
        for at, value in ((2, 99), (24, 32), (14, 0xFFFF), (28, 3)):
            corrupted = bytearray(data)
            struct.pack_into("<H", corrupted, at, value)
            with self.assertRaises(ValueError):
                x86.load(corrupted, plan(corrupted, "mz"))

    def test_ne_real_far_call_return_and_segment_fixups(self):
        # Synthetic loader resolves an internal far call, reads the second segment and returns.
        data = ne(
            records=[(3, 0, 1, 1, 16)],
            links={0: bytes.fromhex("9affff0000f4"), 16: b"\xa1\0\0\xcb"},
            data=b"\x34\x12",
            data_records=[(2, 0, 2, 2, 0), (5, 0, 4, 1, 16)],
            data_links={2: 65535, 4: 65535},
        )
        cfg = plan(data, "ne", entry=[1, 0], expect={"ax": 0x1234, "sp": 65534})
        registers, regions, *_ = x86.load(data, cfg)
        self.assertEqual(registers["ds"], 16)
        self.assertEqual(dict(regions)[0x20000][:6], bytes.fromhex("341210001000"))
        self.assertTrue(x86.execute(data, cfg)["ok"])
        source = bytearray(ne(links={0: b"\xf4"}))
        struct.pack_into("<H", source, 0x96, 1)
        struct.pack_into("<H", source, 0xD8, 0)
        self.assertTrue(x86.execute(source, plan(source, "ne"))["ok"])

    def test_ne_import_stub_and_extension(self):
        extend = skill("build-pc98-ne-toolchain", "ne_extend")
        source = ne(links={3: b"\xf4"})
        new, _, _ = extend.extend(
            source,
            dict(
                format=extend.FORMAT,
                segment=1,
                source_sha256=extend.sha(source),
                reason="exercise import",
                hook={"op": "call", "offset": 0, "before_hex": "909090"},
                operations=[["call_import", 1, 37], ["ret"]],
            ),
        )
        with self.assertRaisesRegex(ValueError, "service table"):
            x86.load(new, plan(new, "ne", entry=[1, 0]))
        cfg = plan(new, "ne", entry=[1, 0], imports={"USER#37": [12, 0]}, expect={"ax": 12, "sp": 65534})
        report = x86.execute(new, cfg)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["events"][0]["name"], "USER#37")

    def test_ne_invalid_layout_and_unsupported_fixups(self):
        for data in (
            ne(iterated=True),
            ne(records=[(5, 4, 0, 1, 1)]),
            ne(records=[(5, 1, 0, 1, 37)], links={0: 65535}),
        ):
            with self.assertRaises(ValueError):
                x86.load(data, plan(data, "ne", entry=[1, 0]))
        for entry in ([0, 0], [1, 128], [2, 0]):
            with self.assertRaises(ValueError):
                x86.load(ne(), plan(ne(), "ne", entry=entry))

    def test_input_identity_range_and_availability_errors(self):
        raw = b"\xf4"
        options: dict[str, Any]
        for options in (
            {"kind": "other"},
            {"entry": [1]},
            {"entry": [65535, 32]},
            {"interrupts": {"256": 0}},
            {"watch": {"1": "a", "0x01": "b"}},
            {"memory": {"0x10100": "ff"}},
            {"registers": {"cs": 1}},
            {"imports": {"USER#1": [2, 0]}},
            {"max_steps": 0},
            {"timeout_ms": 0},
        ):
            with self.assertRaises(ValueError):
                x86.load(raw, plan(raw, **options))
        with self.assertRaisesRegex(ValueError, "hash"):
            x86.load(raw, plan(b""))
        with patch.dict(sys.modules, {"unicorn": None}), self.assertRaisesRegex(ValueError, "optional"):
            x86.execute(raw, plan(raw))

    def test_cli_disabled_preflight_and_failed_assertion(self):
        raw = bytes.fromhex("40f4")
        binary = self.root / "tiny.com"
        binary.write_bytes(raw)
        src = dump(self.root / "plan", plan(raw, expect={"ax": 2}))
        out = self.root / "report"
        policy = dump(
            self.root / "policy",
            {
                "format": "pc98-skill-options-v1",
                "skill": "debug-pc98-dosbox-x",
                "options": {"allow_runtime_checks": False},
            },
        )

        def invoke(status, *extra):
            args = ["x86_probe", "--input", str(binary), "--plan", str(src), "--output", str(out), *extra]
            with (
                patch.object(sys, "argv", args),
                redirect_stderr(StringIO()),
                redirect_stdout(StringIO()),
                self.assertRaises(SystemExit) as exit_info,
            ):
                runpy.run_path(x86.__file__, run_name="__main__")
            self.assertEqual(exit_info.exception.code, status)

        invoke(2, "--config", str(policy))
        self.assertFalse(out.exists())
        invoke(0, "--config", str(policy), "--check")
        self.assertIn("preflight", json.loads(out.read_text("utf-8"))["format"])
        invoke(1)
        self.assertEqual(json.loads(out.read_text("utf-8"))["mismatches"]["ax"]["actual"], 1)
