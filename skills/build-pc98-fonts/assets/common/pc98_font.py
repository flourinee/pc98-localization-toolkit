# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

from pc98_toolkit.io import atomic_json
from pc98_toolkit.io import atomic_write as atomic_write

write_json = atomic_json
from .bmp1 import Bmp1Image as Bmp1Image
from .bmp1 import verify_bmp as verify_bmp
from .font_map import (
    MAP_FORMAT as MAP_FORMAT,
)
from .font_map import (
    REQUIRED_CHARS_FORMAT as REQUIRED_CHARS_FORMAT,
)
from .font_map import (
    Allocation as Allocation,
)
from .font_map import (
    FontEntry as FontEntry,
)
from .font_map import (
    FontLayout as FontLayout,
)
from .font_map import (
    FontMap as FontMap,
)
from .font_map import (
    FontMapData as FontMapData,
)
from .font_map import (
    FontSlot as FontSlot,
)
from .font_map import (
    build_font_map as build_font_map,
)
from .font_map import (
    decode_text as decode_text,
)
from .font_map import (
    encode_text as encode_text,
)
from .font_map import (
    font_map_from_data as font_map_from_data,
)
from .font_map import (
    iter_font_slots as iter_font_slots,
)
from .font_map import (
    load_font_map as load_font_map,
)
from .font_map import (
    load_layout as load_layout,
)
from .font_map import (
    slot_for_jis as slot_for_jis,
)
from .sjis import (
    FontToolError as FontToolError,
)
from .sjis import (
    MappingError as MappingError,
)
from .sjis import (
    is_cjk as is_cjk,
)
from .sjis import (
    is_sjis_lead as is_sjis_lead,
)
from .sjis import (
    is_sjis_trail as is_sjis_trail,
)
from .sjis import (
    jis_to_sjis as jis_to_sjis,
)
from .sjis import (
    requires_mapping as requires_mapping,
)
from .sjis import (
    sjis_codec as sjis_codec,
)
from .sjis import (
    sjis_to_jis as sjis_to_jis,
)
from .sjis import (
    validate_scalar as validate_scalar,
)
