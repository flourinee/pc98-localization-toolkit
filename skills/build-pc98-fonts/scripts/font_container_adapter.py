#!/usr/bin/env python3
"""Base interface for converting neutral glyph masks to a game's native font container."""

from __future__ import annotations

import argparse
from abc import ABC, abstractmethod
from dataclasses import dataclass
from collections.abc import Sequence


class FontAdapterError(RuntimeError):
    pass


Mask = Sequence[Sequence[bool]]


@dataclass(frozen=True)
class NativeFontSpec:
    glyph_width: int
    glyph_height: int
    bpp: int
    bit_order: str
    row_order: str
    glyph_order: str


class FontContainerAdapter(ABC):
    """Implement after recovering the target game's real font format."""

    adapter_id = "replace-with-game-font-adapter-id"

    @abstractmethod
    def decode_glyph(self, raw: bytes, spec: NativeFontSpec) -> list[list[bool]]:
        """Decode one native glyph into a neutral boolean mask."""

    @abstractmethod
    def encode_glyph(self, mask: Mask, spec: NativeFontSpec) -> bytes:
        """Encode one neutral mask into the recovered native representation."""

    @abstractmethod
    def inject(self, original_container: bytes, glyphs: dict[int, bytes]) -> bytes:
        """Inject glyphs and repair native headers, compression, and checksums."""

    def verify_glyph_roundtrip(self, mask: Mask, spec: NativeFontSpec) -> None:
        encoded = self.encode_glyph(mask, spec)
        decoded = self.decode_glyph(encoded, spec)
        wanted = [[bool(value) for value in row] for row in mask]
        if decoded != wanted:
            raise FontAdapterError("native glyph encode/decode round trip changed pixels")


class DemoRowMajor1BppAdapter(FontContainerAdapter):
    """Self-test adapter only; it is not a default PC-98 game format."""

    adapter_id = "demo-row-major-1bpp-msb-v1"

    def encode_glyph(self, mask: Mask, spec: NativeFontSpec) -> bytes:
        if spec.bpp != 1 or spec.bit_order != "msb" or spec.row_order != "top-down":
            raise FontAdapterError("demo adapter supports only its explicit test format")
        if len(mask) != spec.glyph_height or any(len(row) != spec.glyph_width for row in mask):
            raise FontAdapterError("mask dimensions disagree with native specification")
        stride = (spec.glyph_width + 7) // 8
        output = bytearray(stride * spec.glyph_height)
        for y, row in enumerate(mask):
            for x, value in enumerate(row):
                if value:
                    output[y * stride + x // 8] |= 1 << (7 - x % 8)
        return bytes(output)

    def decode_glyph(self, raw: bytes, spec: NativeFontSpec) -> list[list[bool]]:
        stride = (spec.glyph_width + 7) // 8
        if len(raw) != stride * spec.glyph_height:
            raise FontAdapterError("native glyph length mismatch")
        return [
            [bool(raw[y * stride + x // 8] & (1 << (7 - x % 8))) for x in range(spec.glyph_width)]
            for y in range(spec.glyph_height)
        ]

    def inject(self, original_container: bytes, glyphs: dict[int, bytes]) -> bytes:
        raise FontAdapterError("demo adapter deliberately assumes no native container layout")


def self_test() -> None:
    spec = NativeFontSpec(9, 3, 1, "msb", "top-down", "explicit-map")
    mask = [
        [True, False, True, False, True, False, True, False, True],
        [False, True, False, True, False, True, False, True, False],
        [True, True, False, False, True, True, False, False, True],
    ]
    DemoRowMajor1BppAdapter().verify_glyph_roundtrip(mask, spec)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("self-test",))
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
        print("font_container_adapter_self_test=ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
