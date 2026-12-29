#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.audit_review_ledger import *  # noqa: F403

if __name__ == "__main__":
    raise SystemExit(main())  # noqa: F405
