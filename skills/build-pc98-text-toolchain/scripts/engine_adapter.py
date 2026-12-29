#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point; implementation lives in the shared runtime."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.engine_adapter import DemoAdapter, EngineAdapter, Reference, StructuralFixup, Token, main, self_test
from pc98_toolkit.errors import AdapterError

__all__ = [
    "AdapterError", "DemoAdapter", "EngineAdapter", "Reference", "StructuralFixup", "Token", "main", "self_test",
]

if __name__ == "__main__":
    raise SystemExit(main())
