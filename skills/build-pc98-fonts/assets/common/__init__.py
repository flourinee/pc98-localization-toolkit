"""Reusable PC-98 font and custom Shift-JIS mapping helpers."""

from .pc98_font import (
    FontLayout,
    FontMap,
    FontToolError,
    MappingError,
    build_font_map,
    decode_text,
    encode_text,
    is_cjk,
    jis_to_sjis,
    load_font_map,
    load_layout,
    requires_mapping,
    sjis_to_jis,
)

__all__ = [
    "FontLayout",
    "FontMap",
    "FontToolError",
    "MappingError",
    "build_font_map",
    "decode_text",
    "encode_text",
    "is_cjk",
    "jis_to_sjis",
    "load_font_map",
    "load_layout",
    "requires_mapping",
    "sjis_to_jis",
]
