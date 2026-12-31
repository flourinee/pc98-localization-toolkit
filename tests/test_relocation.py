# SPDX-License-Identifier: GPL-2.0-only
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/pc98-runtime"))
from pc98_toolkit.errors import AdapterError, ToolkitError
from pc98_toolkit.io import digest
from pc98_toolkit.relocation import Pointer, migrate_table, relocate
from pc98_toolkit.static_adapter import SpecAdapter
from pc98_toolkit.static_interpreter import main
from pc98_toolkit.static_op_spec import load_spec
from pc98_toolkit.static_vm import execute

__all__ = ["SPEC", "DATA", "SpecAdapter", "digest", "relocate", "load_spec", "execute", "main"]

EXAMPLE = ROOT / "examples/static-interpreter"
SPEC = EXAMPLE / "op-spec.json"
DATA = (EXAMPLE / "SCENE.BIN").read_bytes()


class RelocationTests(unittest.TestCase):
    def test_round_trip_and_changed_internal_offsets(self):
        adapter = SpecAdapter(load_spec(SPEC))
        for edits, targets in [
            ({}, [12, 23]),
            ({7: "LONG"}, [14, 25]),
            ({7: "Y", 12: "LONG"}, [11, 23]),
            ({12: "LONG"}, [12, 24]),
        ]:
            data, summary = relocate(adapter, DATA, edits)
            self.assertTrue(summary["audit"]["ok"])
            self.assertEqual(
                targets, [adapter.target(t, "address") for t in adapter.parse(data) if t.name in ("call", "branch")]
            )
            self.assertEqual(adapter.references(data), adapter.references(DATA))
            for choice in (True, False):
                state = {"choice": choice}
                actual = execute(adapter, data, initial_state=state)
                self.assertTrue(actual["complete"])
                self.assertEqual(execute(adapter, DATA, initial_state=state)["state"], actual["state"])
        self.assertEqual(relocate(adapter, DATA, {})[0], DATA)

    def test_integrity(self):
        a = SpecAdapter(load_spec(SPEC), direct_relocation=True)
        with self.assertRaisesRegex(ValueError, "non-address"):
            a.verify_rebuild(DATA, DATA[:1] + b"\x05" + DATA[2:])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            a.verify_rebuild(DATA, DATA + b"\0")
        with self.assertRaisesRegex(ValueError, "unknown"):
            relocate(a, b"\xff", {})
        with self.assertRaisesRegex(ValueError, "not a known"):
            relocate(a, DATA[:5] + b"\x01" + DATA[6:], {})
        with self.assertRaisesRegex(ValueError, "invalid rebuilt"):
            relocate(a, DATA, {1: "x"})
        a.rules["branch"]["semantics"]["flow"]["target"] = {"var": "counter"}
        with self.assertRaisesRegex(ValueError, "indirect"):
            relocate(a, DATA, {})

    def test_external(self):
        src = b"XX\x00\x02\xff"
        fields = [Pointer(2, 2, 10, 4, big=True), Pointer(4, 1, base=5, signed=True)]
        self.assertEqual(migrate_table(src, fields, {18: 22, 4: 6}), b"XX\x00\x03\x01")
        for bad in (Pointer(-1, 2), Pointer(1, 2, unit=0), Pointer(1, 2, unit=2), Pointer(2, 1)):
            with self.assertRaises(AdapterError):
                migrate_table(bytes(3), [bad], {} if bad.offset == 2 else {0: 1})
        with self.assertRaises(ToolkitError):
            migrate_table(src, fields, {18: 22, 4: 900})

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            edits = root / "request.json"
            edits.write_text(
                json.dumps({"source_sha256": digest(DATA), "translations": {"SCENE.BIN:message:0": "LONG"}})
            )
            args = [
                "relocate",
                "--spec",
                str(SPEC),
                "--input",
                str(EXAMPLE / "SCENE.BIN"),
                "--edits",
                str(edits),
                "--output",
                str(root / "new"),
            ]
            self.assertEqual(main(args), 0)
            report = json.loads((root / "new/relocation.json").read_bytes())
            self.assertEqual(len(report["fixups"]["SCENE.BIN"]), 2)
            self.assertEqual(report["output_sha256"], digest((root / "new/stream.bin").read_bytes()))
            edits.write_text("{}")
            with self.assertRaises(SystemExit):
                main(args)
