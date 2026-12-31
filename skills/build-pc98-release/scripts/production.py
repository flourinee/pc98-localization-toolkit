#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point for portable production plans."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from plan_tools import main as main
from plan_tools import process as process

if __name__ == "__main__":
    raise SystemExit(main())
