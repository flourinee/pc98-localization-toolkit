#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Generate and run static interpreters from recovered OP specifications."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.static_interpreter import main

if __name__ == "__main__":
    raise SystemExit(main())
