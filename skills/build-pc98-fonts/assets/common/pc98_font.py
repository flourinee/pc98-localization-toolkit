# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

from pc98_toolkit.io import atomic_write as atomic_write, atomic_json

write_json = atomic_json
from .bmp1 import Bmp1Image as Bmp1Image, verify_bmp as verify_bmp
from .font_map import (
    MAP_FORMAT as MAP_FORMAT,
    REQUIRED_CHARS_FORMAT as REQUIRED_CHARS_FORMAT,
    FontLayout as FontLayout,
    load_layout as load_layout,
    FontEntry as FontEntry,
    Allocation as Allocation,
    FontMapData as FontMapData,
    FontSlot as FontSlot,
    slot_for_jis as slot_for_jis,
    iter_font_slots as iter_font_slots,
    FontMap as FontMap,
    font_map_from_data as font_map_from_data,
    load_font_map as load_font_map,
    build_font_map as build_font_map,
    encode_text as encode_text,
    decode_text as decode_text,
)
from .sjis import (
    FontToolError as FontToolError,
    MappingError as MappingError,
    sjis_codec as sjis_codec,
    is_cjk as is_cjk,
    validate_scalar as validate_scalar,
    requires_mapping as requires_mapping,
    is_sjis_lead as is_sjis_lead,
    is_sjis_trail as is_sjis_trail,
    jis_to_sjis as jis_to_sjis,
    sjis_to_jis as sjis_to_jis,
)
