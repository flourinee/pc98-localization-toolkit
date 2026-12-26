"""Reusable PC-98 font and custom Shift-JIS mapping helpers."""

from pathlib import Path
import sys

# A source distribution carries the same runtime beside common/ or assets/.
_here = Path(__file__).resolve()
for _runtime in (_here.parents[1], _here.parents[2], _here.parents[3] / "pc98-runtime"):
    if (_runtime / "pc98_toolkit").is_dir():
        sys.path.insert(0, str(_runtime))
        break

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
