#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check migrated runtime logic and strictly type-check the new shared interfaces."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'skills/pc98-runtime/pc98_toolkit'


def main():
    commands = [
        ['ruff', 'check', PACKAGE],
        ['ruff', 'check', '--extend-select', 'F401,F841',
         *(PACKAGE + '/' + name for name in ('io.py', 'errors.py', 'contracts.py'))],
        ['mypy'],
    ]
    for command in commands:
        result = subprocess.run([sys.executable, '-m', *command], cwd=ROOT)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
