#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Discover unittest cases and record machine-readable execution counts."""

import argparse
import unittest
from pathlib import Path

from bundle import write_json
from pc98_toolkit.io import fingerprint


def case_ids(suite):
    for child in suite:
        if isinstance(child, unittest.TestSuite):
            yield from case_ids(child)
        else:
            yield child.id()


class RecordedResult(unittest.TextTestResult):
    """Record actual starts, including failures and skips, before unittest releases cases."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.executed: list[str] = []

    def startTest(self, test):
        self.executed.append(test.id())
        super().startTest(test)


def run(start, pattern, report, shard=(0, 1)):
    loader = unittest.TestLoader()
    discovered = loader.discover(str(start), pattern=pattern)
    index, workers = shard
    # Discovery yields one suite per module. Keep module/class fixtures together.
    groups = [group for group in discovered if group.countTestCases()]
    suite = unittest.TestSuite(groups[index::workers])
    expected = list(case_ids(suite))
    inventory = fingerprint(sorted(case_ids(discovered)))
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult).run(suite)
    assert isinstance(result, RecordedResult)
    counts = {
        "tests": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "expected_failures": len(result.expectedFailures),
        "unexpected_successes": len(result.unexpectedSuccesses),
    }
    ok = (
        result.wasSuccessful()
        and counts["tests"] > 0
        and counts["skipped"] == 0
        and len(set(expected)) == len(expected) == counts["tests"]
        and result.executed == expected
    )
    write_json(
        Path(report),
        {
            "format": "pc98-unittest-result-v1",
            "ok": ok,
            "counts": counts,
            "discovery_sha256": inventory,
            "executed_ids": result.executed,
        },
    )
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, type=Path)
    parser.add_argument("--pattern", required=True)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument(
        "--shard",
        type=int,
        nargs=2,
        default=(0, 1),
        metavar=("INDEX", "COUNT"),
        help="Run one zero-based partition of the discovered modules",
    )
    args = parser.parse_args()
    if not 0 <= args.shard[0] < args.shard[1]:
        parser.error("expected 0 <= INDEX < COUNT")
    return 0 if run(args.start, args.pattern, args.report, args.shard) else 1


if __name__ == "__main__":
    raise SystemExit(main())
