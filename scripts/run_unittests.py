#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Discover unittest cases and record machine-readable execution counts."""
import argparse
from pathlib import Path
import unittest

from bundle import write_json


def run(start, pattern, report):
    loader = unittest.TestLoader()
    suite = loader.discover(str(start), pattern=pattern)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    counts = {'tests': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'skipped': len(result.skipped),
              'expected_failures': len(result.expectedFailures),
              'unexpected_successes': len(result.unexpectedSuccesses)}
    ok = result.wasSuccessful() and counts['tests'] > 0 and counts['skipped'] == 0
    write_json(Path(report), {'format': 'pc98-unittest-result-v1', 'ok': ok, 'counts': counts})
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', required=True, type=Path)
    parser.add_argument('--pattern', required=True)
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args()
    return 0 if run(args.start, args.pattern, args.report) else 1


if __name__ == '__main__':
    raise SystemExit(main())
