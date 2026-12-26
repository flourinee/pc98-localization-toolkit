# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

from pc98_toolkit.font_codec import (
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
