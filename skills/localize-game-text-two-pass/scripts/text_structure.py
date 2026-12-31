#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.audit_localization import DEFAULT_PLACEHOLDERS
from pc98_toolkit.io import atomic_text as write_new
from pc98_toolkit.io import protect_inputs
from pc98_toolkit.text_structure import (
    FORMAT,
    digest,
    ensure_plain,
    find_spans,
    fingerprint,
    main,
    restore_text,
    restore_validated,
    split_text,
    validate_structure,
)

__all__ = [
    "DEFAULT_PLACEHOLDERS",
    "FORMAT",
    "digest",
    "ensure_plain",
    "find_spans",
    "fingerprint",
    "main",
    "protect_inputs",
    "restore_text",
    "restore_validated",
    "split_text",
    "validate_structure",
    "write_new",
]

if __name__ == "__main__":
    raise SystemExit(main())
