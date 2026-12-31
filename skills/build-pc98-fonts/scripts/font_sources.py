# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path

_base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_base if (_base / "pc98_toolkit").is_dir() else _base.parent / "pc98-runtime"))
from pc98_toolkit.font_sources import file_item, load_profile, profile_inputs, sha, wqy_profile
from pc98_toolkit.io import sha256_file

__all__ = [
    "file_item",
    "load_profile",
    "profile_inputs",
    "sha",
    "sha256_file",
    "wqy_profile",
]
