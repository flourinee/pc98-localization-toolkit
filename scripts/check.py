#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run public checks in subprocesses and require all declared tests to execute."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from bundle import ROOT, write_json
from validate import validate

def run_command(label, command, logs, *, unittest_report=None):
    if unittest_report is not None:
        unittest_report.unlink(missing_ok=True)
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    content = result.stdout + result.stderr
    (logs / (label + ".txt")).write_text(content, encoding="utf-8")
    entry = {"name": label, "exit_code": result.returncode, "skipped_tests": False, "ok": result.returncode == 0}
    if unittest_report is not None:
        try:
            stats = json.loads(unittest_report.read_text(encoding='utf-8'))
            counts = stats['counts']
            keys = ('tests', 'failures', 'errors', 'skipped', 'expected_failures', 'unexpected_successes')
            valid = (stats.get('format') == 'pc98-unittest-result-v1' and
                     all(type(counts.get(key)) is int and counts[key] >= 0 for key in keys))
            entry.update(counts=counts, skipped_tests=bool(counts.get('skipped')))
            entry['ok'] = (entry['ok'] and valid and stats.get('ok') is True and counts['tests'] > 0
                           and not any(counts[key] for key in ('failures', 'errors', 'skipped', 'unexpected_successes')))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            entry.update(ok=False, result_error=str(error))
    print(label + ": " + ("passed" if entry["ok"] else "FAILED"), flush=True)
    if not entry["ok"]:
        print(content[-6000:], flush=True)
    return entry

def check(report, coverage=False):
    report = Path(report).resolve()
    logs = report.parent / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    structure = validate(ROOT)
    if not structure["ok"]:
        write_json(report, {"ok": False, "structure": structure})
        return False
    python = [sys.executable, "-X", "utf8", "-B"]
    runner = python
    coverage_file = report.parent / 'coverage' / '.coverage'
    if coverage:
        coverage_file.parent.mkdir(parents=True, exist_ok=True)
        for previous in coverage_file.parent.glob('.coverage*'):
            if previous.is_file():
                previous.unlink()
        runner = python + ['-m', 'coverage', 'run', '--parallel-mode', '--data-file', str(coverage_file),
                           '--rcfile', str(ROOT / 'pyproject.toml')]
    suites = [
        ('pc98-integration', 'skills/build-pc98-release/scripts', 'test_pc98_suite.py'),
        ('ne-audits', 'skills/build-pc98-ne-toolchain/tests', 'test_ne_tools.py'),
        ('review-ledger', 'skills/localize-game-text-two-pass/scripts', 'test_audit_review_ledger.py'),
        ('font-canvas', 'skills/compose-native-font-canvas/scripts', 'test_font_canvas.py'),
        ('distribution', 'tests', 'test_*.py'),
    ]
    results = []
    for name, start, pattern in suites:
        stats = logs / (name + '.json')
        command = runner + ['scripts/run_unittests.py', '--start', start, '--pattern', pattern, '--report', str(stats)]
        results.append(run_command(name, command, logs, unittest_report=stats))
    tests = [
        ("compression", ["skills/game-compression-codecs/scripts/lzss_toolkit.py", "selftest"]),
        ("font-adapter", ["skills/build-pc98-fonts/scripts/font_container_adapter.py", "self-test"]),
        ("wqy-sources", ["skills/build-pc98-release/scripts/package_gpl_release.py", "verify"]),
    ]
    results.extend(run_command(name, python + command, logs) for name, command in tests)
    # Exercise the actual flat deployment from the public installer.
    with tempfile.TemporaryDirectory(prefix="pc98-public-install-") as temp:
        target = Path(temp) / "installed skills"
        steps = [
            ("install-smoke", ["scripts/install.py", "install", "--target", str(target)]),
            ("verify-install", ["scripts/install.py", "verify", "--target", str(target)]),
            ("installed-example", ["scripts/run_example.py", "--skills-dir", str(target), "--out", str(Path(temp) / "演示 output")]),
            ("uninstall-smoke", ["scripts/install.py", "uninstall", "--target", str(target)]),
        ]
        for name, command in steps:
            entry = run_command(name, python + command, logs)
            results.append(entry)
            if not entry["ok"]:
                break
    if coverage:
        commands = [
            ('coverage-combine', ['combine', '--data-file', str(coverage_file), str(coverage_file.parent)]),
            ('coverage-json', ['json', '--data-file', str(coverage_file), '-o', str(coverage_file.parent / 'coverage.json')]),
            ('coverage-xml', ['xml', '--data-file', str(coverage_file), '-o', str(coverage_file.parent / 'coverage.xml')]),
        ]
        for name, command in commands:
            entry = run_command(name, python + ['-m', 'coverage', *command], logs)
            results.append(entry)
            if not entry['ok']:
                break
    result = {"ok": all(r["ok"] for r in results), "python": sys.version.split()[0], "platform": sys.platform, "structure": structure, "checks": results, "scope": "Source tools, synthetic fixtures and installer behavior; no native game/emulator verification."}
    if coverage and (coverage_file.parent / 'coverage.json').is_file():
        result['coverage'] = {'scope': 'Shared runtime imported in unittest runner processes; isolated child audits are separate behavior checks.',
                              'totals': json.loads((coverage_file.parent / 'coverage.json').read_text(encoding='utf-8'))['totals']}
    write_json(report, result)
    return result["ok"]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts" / "checks" / "report.json")
    parser.add_argument('--coverage', action='store_true', help='Write shared-runtime branch coverage JSON/XML (development dependencies required)')
    args = parser.parse_args()
    return 0 if check(args.report, coverage=args.coverage) else 1

if __name__ == "__main__":
    raise SystemExit(main())
