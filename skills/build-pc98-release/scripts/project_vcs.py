#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point; implementation lives in the shared runtime."""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))

from pc98_toolkit.io import CLI_ERRORS, atomic_json, read_json
from pc98_toolkit.options import PROJECT_VCS_STATE, configured_args
from pc98_toolkit.project_vcs import checkpoint, command, ensure, main, record_state, svn_info

__all__ = [
    "CLI_ERRORS",
    "PROJECT_VCS_STATE",
    "atomic_json",
    "checkpoint",
    "command",
    "configured_args",
    "ensure",
    "main",
    "read_json",
    "record_state",
    "shutil",
    "svn_info",
]

if __name__ == "__main__":
    raise SystemExit(main())
