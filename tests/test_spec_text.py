# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic bytecode fixtures for source decoding and localized text readback."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from test_static_interpreter import EXAMPLE, rule

from pc98_toolkit.address_fields import PageBinding
from pc98_toolkit.errors import AdapterError
from pc98_toolkit.font_codec import LoadedFontMap
from pc98_toolkit.relocation import relocate_by_id, relocate_pages
from pc98_toolkit.static_adapter import SpecAdapter, create_adapter
from pc98_toolkit.static_op_spec import load_spec, validate_spec
from pc98_toolkit.static_vm import control_flow, execute


def make_spec(*rules, encoding="cp932"):
    spec = load_spec(EXAMPLE / "op-spec.json")
    return replace(spec, data=validate_spec(dict(spec.data, rules=list(rules), encoding=encoding)))


def message(terminator="5c"):
    return rule(
        "message",
        "30",
        [{"name": "body", "type": "cstring", "terminator_hex": terminator}],
        kind="text",
        text={"operand": "body"},
    )


class StringBoundaries(unittest.TestCase):
    def test_shift_jis_trail_is_never_a_delimiter(self):
        for encoding in ("ms932", "shift_jis"):
            adapter = SpecAdapter(make_spec(message(), encoding=encoding))
            source = b"0\x81\x5c\x5c"
            self.assertEqual(adapter.parse(source)[0].text, "―")
            self.assertEqual(adapter.rebuild(source, {0: "A―B"}), b"0A\x81\x5cB\x5c")
            with self.assertRaisesRegex(AdapterError, "unterminated"):
                adapter.parse(source[:-1])
            with self.assertRaisesRegex(AdapterError, "terminator"):
                adapter.rebuild(source, {0: "A\\B"})

    def test_multibyte_delimiter_and_overlap(self):
        adapter = SpecAdapter(make_spec(message("5c5c")))
        source = b"0\x81\x5c\x5c\x5c"
        self.assertEqual(adapter.parse(source)[0].text, "―")
        self.assertEqual(adapter.rebuild(source, {0: "A\\B"}), b"0A\\B\\\\")
        with self.assertRaisesRegex(AdapterError, "terminator"):
            adapter.rebuild(source, {0: "A\\"})

    def test_other_codecs_keep_their_byte_delimiters(self):
        adapter = SpecAdapter(make_spec(message(), encoding="latin_1"))
        self.assertEqual(adapter.parse(b"0\xe1\\")[0].text, "á")


class OperandSplice(unittest.TestCase):
    def test_preserve_noncanonical_tags_and_move_trailing_targets(self):
        record = rule(
            "choice",
            "3f",
            [
                {"name": "tag", "type": "string", "length": 2},
                {"name": "size", "type": "u16be"},
                {"name": "body", "type": "string", "length": {"param": "size"}},
                {"name": "where", "type": "u16le", "target": {"base": "file"}},
            ],
            kind="text",
            text={"operand": "body"},
        )
        adapter = SpecAdapter(make_spec(record))
        # FA40 and EEEF are two distinct spellings of the same CP932 character.
        old = b"?\xfa\x40\x00\x01A\x00\x00"
        (token,) = adapter.parse(old)
        self.assertEqual(token.metadata["text_span"], (5, 6))
        self.assertEqual(token.metadata["address_offsets"], {"where": 6})
        new = adapter.rebuild(old, {0: "日本"})
        self.assertEqual(new, b"?\xfa\x40\x00\x04" + "日本".encode("cp932") + b"\0\0")
        self.assertEqual(adapter.parse(new)[0].metadata["address_offsets"], {"where": 9})
        self.assertEqual(adapter.rebuild(old, {}), old)

    def test_reject_ambiguous_length_updates(self):
        size = {"name": "size", "type": "u8"}
        text = {"name": "body", "type": "string", "length": {"param": "size"}}
        tag = {"name": "tag", "type": "bytes", "length": {"param": "size"}}
        for fields, source, reason in (
            ([size, text, tag], b"?\x01AB", "shared length"),
            ([dict(size, target={"base": "file"}), text], b"?\x01A", "also used as target"),
        ):
            adapter = SpecAdapter(make_spec(rule("choice", "3f", fields, kind="text", text={"operand": "body"})))
            with self.assertRaisesRegex(AdapterError, reason):
                adapter.rebuild(source, {0: "ABC"})


def jump():
    return rule(
        "go",
        "01",
        [{"name": "dest", "type": "u8", "target": {"base": "file"}}],
        flow={"type": "jump", "target": "dest"},
    )


class OperandReferences(unittest.TestCase):
    def test_bind_destination_page_without_changing_original_adapter(self):
        adapter = SpecAdapter(make_spec(jump(), message(), rule("end", "00")), "caller")
        target = adapter.derive(stream_id="sub")
        previous = target.parse(b"0A\\\0")[-1]
        current = target.parse(b"0AB\\\0")[-1]
        binding = PageBinding({3: previous}, {4: current}, {3: 4})
        linked = adapter.derive(
            direct_relocation=True,
            protected_offsets=[0],
            output_offsets=[0],
            external_links={"caller:go:0": "sub"},
            bindings={("caller:go:0", "dest"): binding},
        )
        self.assertEqual(adapter.bindings, {})
        self.assertEqual(adapter.external_links, {})
        self.assertEqual(adapter.protected_offsets, ())
        self.assertEqual(adapter.output_offsets, ())
        self.assertFalse(adapter.direct_relocation)
        self.assertTrue(linked.direct_relocation)
        self.assertEqual(linked.references(b"\1\3"), linked.references(b"\1\4", rebuilt=True))
        self.assertEqual(linked.reference_target_ids(b"\1\3"), {"caller:go:0", "sub:end:0"})
        linked.verify_rebuild(b"\1\3", b"\1\3", no_edit=True)
        with self.assertRaisesRegex(AdapterError, "known instruction boundary"):
            linked.references(b"\1\3", rebuilt=True)

    def test_relocation_only_masks_verified_mixed_addresses(self):
        choice = message()
        choice["operands"].append({"name": "dest", "type": "u8", "target": {"base": "file"}})
        adapter = SpecAdapter(make_spec(choice, rule("end", "00")), direct_relocation=True)
        source = b"0A\\\4\0"
        result = b"0AB\\\5\0"
        self.assertTrue(adapter.audit_rebuild(source, result, {0: "AB"})["ok"])
        self.assertFalse(adapter.audit_rebuild(source, result, {0: "AC"})["ok"])
        self.assertFalse(adapter.audit_rebuild(source, b"0AB\\\0\0", {0: "AB"})["ok"])


class LocalizedReadback(unittest.TestCase):
    def test_native_source_and_custom_output_can_share_byte_values(self):
        # The custom slot contains a byte that also terminates a string.
        record = message()
        record["operands"].insert(0, {"name": "tag", "type": "string", "length": 2})
        mapping = LoadedFontMap.from_mapping({"简": b"\x81\x5c"})
        adapter = SpecAdapter(make_spec(record), font_map=mapping)
        original = b"0\x81\x5c\x81\x5c\\"
        self.assertEqual(adapter.parse(original)[0].text, "―")
        self.assertEqual(adapter.rebuild(original, {0: "简"}), original)
        (localized,) = adapter.parse_output(original)
        self.assertEqual(localized.text, "简")
        self.assertEqual(localized.metadata["parameters"], {"body": "简", "tag": "―"})
        self.assertEqual(adapter.parse(original)[0].text, "―")
        accepted = adapter.audit_rebuild(original, original, {0: "简"})
        self.assertTrue(accepted["ok"], accepted)
        self.assertTrue(accepted["checks"]["no_edit_roundtrip"])
        # Leaving this source glyph untranslated would display a different character.
        self.assertFalse(adapter.audit_rebuild(original, original, {})["ok"])
        with self.assertRaisesRegex(AdapterError, "belongs to"):
            adapter.rebuild(original, {0: "―"})
        with self.assertRaisesRegex(AdapterError, "not in font map"):
            adapter.rebuild(original, {0: "译"})

    def test_map_from_generated_profile_and_ascii_fallback(self):
        spec = load_spec(EXAMPLE / "op-spec.json")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "font.json"
            path.write_text('{"简":"f040"}', encoding="utf8")
            profile = {
                "encoding": spec.data["encoding"],
                "adapter_id": spec.data["adapter_id"],
                "_paths": {"op_spec": spec.path, "font_map": str(path)},
            }
            adapter = create_adapter(profile, {"file": "s", "size": 3, "sha256": "", "records": []})
        output = adapter.rebuild(b"0\x01A", {0: "A简"})
        self.assertEqual(output, b"0\x03A\xf0\x40")
        self.assertEqual(adapter.parse_output(output)[0].text, "A简")
        with self.assertRaises(AdapterError):
            adapter.parse(output)
        with self.assertRaisesRegex(AdapterError, "cannot decode"):
            adapter.parse_output(b"0\x01\x81")

    def test_invalid_slot_or_codec_is_not_silently_accepted(self):
        for slot in (b"X", b"AB", b"\x81\x7f"):
            with self.assertRaisesRegex(AdapterError, "Shift-JIS font slot"):
                SpecAdapter(make_spec(message()), font_map=LoadedFontMap.from_mapping({"简": slot}))
        adapter = SpecAdapter(
            make_spec(message(), encoding="utf8"), font_map=LoadedFontMap.from_mapping({"简": b"\xf0\x40"})
        )
        with self.assertRaisesRegex(AdapterError, "fallback codec"):
            adapter.parse_output(b"0X\\")
        with self.assertRaisesRegex(AdapterError, "fallback codec"):
            adapter.rebuild(b"0X\\", {0: "简"})


def glyphs():
    sjis = rule(
        "dbcs",
        "81",
        kind="text",
        text={"length": 2, "run": "line", "encoding": "ms932", "trail_ranges": [[64, 126], [128, 252]]},
    )
    sjis["match"] = {"ranges": [[129, 159], [224, 252]]}
    ascii_unit = rule("latin", "41", kind="text", text={"length": 1, "run": "line"})
    ascii_unit["match"] = {"ranges": [[65, 90]]}
    return [sjis, ascii_unit]


class TextRuns(unittest.TestCase):
    def test_variable_length_runs_keep_opcode_precedence_and_local_entry_points(self):
        end = rule("end", "00", flow={"type": "halt"})
        adapter = SpecAdapter(make_spec(jump(), end, rule("pause", "50"), *glyphs()), "scene")
        source = b"\x01\x06" + "日本語A".encode("cp932") + b"PB\0"
        records = adapter.parse(source)
        self.assertEqual(
            [(t.name, t.text) for t in records],
            [("go", ""), ("line", "日本"), ("line", "語A"), ("pause", ""), ("line", "B"), ("end", "")],
        )
        self.assertTrue(control_flow(adapter, source)["complete"])
        self.assertTrue(execute(adapter, source)["complete"])
        result, report = relocate_by_id(adapter, source, {"scene:line:0": "ABC", "scene:line:1": "次"})
        self.assertEqual(result, b"\x01\x05ABC" + "次".encode("cp932") + b"PB\0")
        self.assertTrue(report["audit"]["ok"])
        self.assertEqual(adapter.references(result), adapter.references(source))
        self.assertEqual(adapter.references(source)[0].target_id, "scene:line:1")
        with self.assertRaisesRegex(AdapterError, "ambiguous|unknown|boundary"):
            relocate_by_id(adapter, source, {"scene:line:0": "APA"})

    def test_backward_references_mixed_operands_and_manual_protection(self):
        label = message()
        label["operands"].insert(0, {"name": "dest", "type": "u8", "target": {"base": "file"}})
        adapter = SpecAdapter(make_spec(label, jump(), *glyphs()), protected_offsets=[1])
        source = b"ABCDE0\2Q\\\1\3"
        self.assertEqual([t.text for t in adapter.parse(source)], ["A", "B", "C", "DE", "Q", ""])
        self.assertEqual([t.text for t in adapter.parse_output(source, protected_offsets=[4])], ["ABCD", "E", "Q", ""])
        with self.assertRaisesRegex(AdapterError, "not a record boundary"):
            adapter.parse("日".encode("cp932"))
        constant = rule("back", "02", flow={"type": "jump", "target": 1})
        model = SpecAdapter(make_spec(constant, *glyphs()))
        self.assertEqual([t.text for t in model.parse(b"ABC\2")], ["A", "BC", ""])

    def test_explicit_entry_tracks_the_translated_run(self):
        adapter = SpecAdapter(make_spec(*glyphs()), "scene", protected_offsets=[2])
        output, report = relocate_by_id(adapter, b"ABCD", {"scene:line:0": "ABCDE"})
        self.assertEqual(output, b"ABCDECD")
        self.assertEqual([item["after"] for item in report["records"]], [0, 5])
        self.assertEqual(report["records"][1]["id"], "scene:line:1")
        self.assertTrue(report["audit"]["ok"])
        self.assertEqual(adapter.output_offsets, ())

    def test_cross_page_link_addresses_only_protect_destination(self):
        adapter = SpecAdapter(make_spec(jump(), *glyphs()), font_map=LoadedFontMap.from_mapping({"简": b"\xf0\x40"}))
        pages = {"caller": b"ABC\1\2", "sub": "日本".encode("cp932") + b"ABC"}
        # Byte 2 lies in both pages. Only 'sub' has an incoming jump at this address.
        outputs, reports = relocate_pages(
            adapter, pages, {"caller:line:0": "DD", "sub:line:0": "简A简"}, {"caller:go:0": "sub"}
        )
        self.assertEqual(outputs["caller"], b"DD\1\5")
        self.assertEqual(outputs["sub"], b"\xf0\x40A\xf0\x40" + "本ABC".encode("cp932"))
        self.assertEqual(reports["caller"]["links"][0]["target_id"], "sub:line:1")
        self.assertTrue(all(page["audit"]["ok"] for page in reports.values()))

    def test_opt_in_requires_one_pure_rule_family(self):
        dbcs, latin = glyphs()
        for group in ("unknown", "dbcs", "invalid run"):
            with self.assertRaisesRegex(AdapterError, "text run"):
                make_spec(dict(dbcs, text=dict(dbcs["text"], run=group)))
        with self.assertRaisesRegex(AdapterError, "mixes encodings"):
            make_spec(dbcs, dict(latin, text=dict(latin["text"], encoding="ascii")))
        with self.assertRaisesRegex(AdapterError, "per-unit effects"):
            make_spec(dict(dbcs, semantics=None))
        with self.assertRaisesRegex(AdapterError, "computed control-flow"):
            make_spec(dbcs, rule("go", "01", flow={"type": "jump", "target": {"op": "add", "args": [1, 2]}}))
        alternate = dict(latin, text=dict(latin["text"], run="other"))
        adapter = SpecAdapter(make_spec(dbcs, alternate))
        self.assertEqual([t.name for t in adapter.parse("日AB".encode("cp932"))], ["line", "other"])
