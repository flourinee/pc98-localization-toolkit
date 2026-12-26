# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import sys
_base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_base if (_base / "pc98_toolkit").is_dir() else _base.parent / "pc98-runtime"))
from pc98_toolkit.font_sources import *  # noqa: F403
