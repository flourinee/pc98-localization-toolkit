#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point; implementation lives in the shared runtime."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.project_manifest import *  # noqa: F403

if __name__ == "__main__":
    raise SystemExit(main())  # noqa: F405
