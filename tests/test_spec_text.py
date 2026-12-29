# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic bytecode fixtures for source decoding and localized text readback."""
from dataclasses import replace
import unittest

from test_static_interpreter import EXAMPLE, AdapterError, SpecAdapter, load_spec, rule, validate_spec
from pc98_toolkit.address_fields import PageBinding


def make_spec(*rules, encoding="cp932"):
    spec = load_spec(EXAMPLE / "op-spec.json")
    return replace(spec, data=validate_spec(dict(spec.data, rules=list(rules), encoding=encoding)))


def message(terminator="5c"):
    return rule("message", "30", [{"name": "body", "type": "cstring", "terminator_hex": terminator}],
                kind="text", text={"operand": "body"})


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
        record = rule("choice", "3f", [
            {"name": "tag", "type": "string", "length": 2},
            {"name": "size", "type": "u16be"},
            {"name": "body", "type": "string", "length": {"param": "size"}},
            {"name": "where", "type": "u16le", "target": {"base": "file"}},
        ], kind="text", text={"operand": "body"})
        adapter = SpecAdapter(make_spec(record))
        # FA40 and EEEF are two distinct spellings of the same CP932 character.
        old = b"?\xfa\x40\x00\x01A\x00\x00"
        token, = adapter.parse(old)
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
                ([dict(size, target={"base": "file"}), text], b"?\x01A", "also used as target")):
            adapter = SpecAdapter(make_spec(rule("choice", "3f", fields, kind="text", text={"operand": "body"})))
            with self.assertRaisesRegex(AdapterError, reason):
                adapter.rebuild(source, {0: "ABC"})


def jump():
    return rule("go", "01", [{"name": "dest", "type": "u8", "target": {"base": "file"}}],
                flow={"type": "jump", "target": "dest"})


class OperandReferences(unittest.TestCase):
    def test_bind_destination_page_without_changing_original_adapter(self):
        adapter = SpecAdapter(make_spec(jump(), message(), rule("end", "00")), "caller")
        target = adapter.derive(stream_id="sub")
        previous = target.parse(b"0A\\\0")[-1]
        current = target.parse(b"0AB\\\0")[-1]
        binding = PageBinding({3: previous}, {4: current}, {3: 4})
        linked = adapter.derive(direct_relocation=True, protected_offsets=[0], output_offsets=[0],
                                external_links={"caller:go:0": "sub"}, bindings={("caller:go:0", "dest"): binding})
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
