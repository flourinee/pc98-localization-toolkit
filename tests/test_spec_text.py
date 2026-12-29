# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic bytecode fixtures for source decoding and localized text readback."""
from dataclasses import replace
import unittest

from test_static_interpreter import EXAMPLE, AdapterError, SpecAdapter, load_spec, rule, validate_spec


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
