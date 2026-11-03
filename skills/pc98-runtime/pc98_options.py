#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point; implementation lives in the shared runtime."""
from pc98_toolkit.options import *  # noqa: F403

if __name__ == "__main__":
    raise SystemExit(main())  # noqa: F405
