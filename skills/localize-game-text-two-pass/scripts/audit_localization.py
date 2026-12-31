#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.audit_localization import (
    DEFAULT_PLACEHOLDERS,
    DUPLICATE_PUNCTUATION,
    AuditError,
    audit_rows,
    integer,
    load_terms,
    load_visible_controls,
    main,
    visible_controls_from_data,
)
from pc98_toolkit.font_codec import LoadedFontMap, MappingError, encode_mapped_text, load_map

__all__ = [
    "AuditError",
    "DEFAULT_PLACEHOLDERS",
    "DUPLICATE_PUNCTUATION",
    "LoadedFontMap",
    "MappingError",
    "audit_rows",
    "encode_mapped_text",
    "integer",
    "load_map",
    "load_terms",
    "load_visible_controls",
    "main",
    "visible_controls_from_data",
]

if __name__ == "__main__":
    raise SystemExit(main())
