#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check owned Python code and typed contracts, including independent flat tools."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    commands = [
        ['ruff', 'check', 'scripts', 'skills', 'tests', 'components/pc98-native/differential.py',
         'examples/minimal-project/adapter.py'],
        ['ruff', 'check', '--select', 'C901', 'scripts/check.py', 'scripts/check_quality.py',
         'scripts/check_native.py', 'scripts/run_unittests.py', 'skills/pc98-runtime/pc98_toolkit/options.py',
         'skills/pc98-runtime/pc98_toolkit/cli_options.py', 'tests/test_check_tiers.py', 'tests/test_check_runner.py',
         'tests/test_coverage_runtime_options.py', 'tests/fast_suite.py', 'tests/test_compatibility_exports.py'],
        ['mypy'],
    ]
    # Resolve flat callers, compatibility modules and their tests together. The
    # namespaced runtime keeps its independent, fully strict pass above.
    groups = [ROOT / 'scripts', ROOT / 'skills/pc98-runtime', *(ROOT / 'skills').glob('*/scripts'),
              ROOT / 'skills/build-pc98-fonts/assets/common', ROOT / 'tests', ROOT / 'examples/minimal-project',
              ROOT / 'components/pc98-native']
    files = [str(path.relative_to(ROOT)) for group in sorted(groups) for path in sorted(group.glob('*.py'))]
    commands.append(['mypy', '--allow-untyped-defs', '--allow-untyped-calls', '--check-untyped-defs', *files])
    environment = os.environ.copy()
    environment['MYPYPATH'] = str(ROOT / 'skills/pc98-runtime')
    for command in commands:
        result = subprocess.run([sys.executable, '-m', *command], cwd=ROOT, env=environment)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
