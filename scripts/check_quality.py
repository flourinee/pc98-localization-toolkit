#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check owned Python code and typed contracts, including independent flat tools."""
from pathlib import Path
import subprocess
import sys
import os

ROOT = Path(__file__).resolve().parents[1]


def main():
    commands = [
        ['ruff', 'check', 'scripts', 'skills', 'tests', 'components/pc98-native/differential.py',
         'examples/minimal-project/adapter.py'],
        ['mypy'],
    ]
    # Separate invocations preserve the public flat layout: different skills have
    # compatibility modules with identical names. Third-party IDA-MCP is separate.
    groups = [ROOT / 'scripts', ROOT / 'skills/pc98-runtime', *(ROOT / 'skills').glob('*/scripts'),
              ROOT / 'skills/build-pc98-fonts/assets/common', ROOT / 'tests', ROOT / 'examples/minimal-project',
              ROOT / 'components/pc98-native']
    for group in sorted(groups):
        files = [str(path.relative_to(ROOT)) for path in sorted(group.glob('*.py'))]
        if files:
            commands.append(['mypy', '--allow-untyped-defs', '--allow-incomplete-defs', '--allow-untyped-calls', '--no-warn-return-any',
                             '--check-untyped-defs', '--ignore-missing-imports', *files])
    environment = os.environ.copy()
    environment['MYPYPATH'] = str(ROOT / 'skills/pc98-runtime')
    for command in commands:
        result = subprocess.run([sys.executable, '-m', *command], cwd=ROOT, env=environment)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
