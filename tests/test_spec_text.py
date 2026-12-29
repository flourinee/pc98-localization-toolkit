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
