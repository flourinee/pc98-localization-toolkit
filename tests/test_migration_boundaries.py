# SPDX-License-Identifier: GPL-2.0-only
"""Regression cases for shared bindings and bounded range reporting."""
import unittest

from test_ne_tools import fixture
from test_relocation import SPEC, SpecAdapter, load_spec

from ne_audit import _difference_ranges
from pc98_toolkit.address_fields import PageBinding
from pc98_toolkit.engine_adapter import Token


class Boundaries(unittest.TestCase):
    def test_fan_in_and_rebinding(self):
        class Page(dict[int, Token]):
            reads = 0

            def values(self):
                self.reads += 1
                return super().values()

        adapter = SpecAdapter(load_spec(SPEC))
        for identity in ("first", "second"):
            page = Page({i: Token("control", i, 1, b"\x00", metadata={"id": f"{identity}:{i}"})
                         for i in range(10000)})
            binding = PageBinding(page, page, {})
            adapter.bindings = {(str(i), "addr"): binding for i in range(1000)}
            self.assertEqual(adapter.reference_target_ids(b"", tokens=[]), {f"{identity}:{i}" for i in range(10000)})
            self.assertEqual(page.reads, 2)

    def test_ne_limits_and_cross_page(self):
        for n in (0, 99, 100, 101, 32768):
            result = _difference_ranges(bytearray(2*n), b"\1\0" * n)
            self.assertEqual(result["range_count"], n)
            self.assertEqual(result["ranges_omitted"], max(0, n - 100))
            self.assertEqual(result["ranges"], [dict(offset=2*i, bytes=1) for i in range(min(n, 100))])
        left = fixture().ljust(8192, b"\0")
        right = left[:4095] + b"abc" + left[4098:] + b"!"
        self.assertEqual(_difference_ranges(left, right)["ranges"],
                         [dict(offset=4095, bytes=3), dict(offset=8192, bytes=1)])
