#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run fast regression tests, integration checks or complete local release acceptance."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from bundle import ROOT, source_git, write_json
from pc98_toolkit.io import fingerprint
from validate import validate

COUNT_KEYS = ("tests", "failures", "errors", "skipped", "expected_failures", "unexpected_successes")
TIERS = ("fast", "integration", "full")


def run_command(label, command, logs, *, unittest_report=None):
    if unittest_report is not None:
        unittest_report.unlink(missing_ok=True)
    started = time.perf_counter()
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    elapsed = time.perf_counter() - started
    content = result.stdout + result.stderr
    (logs / (label + ".txt")).write_text(content, encoding="utf-8")
    entry = {
        "name": label,
        "exit_code": result.returncode,
        "skipped_tests": False,
        "elapsed_seconds": round(elapsed, 3),
        "ok": result.returncode == 0,
    }
    if unittest_report is not None:
        try:
            stats = json.loads(unittest_report.read_text(encoding="utf-8"))
            if not isinstance(stats, dict) or not isinstance(stats.get("counts"), dict):
                raise ValueError("invalid unittest result")
            counts = stats["counts"]
            valid = stats.get("format") == "pc98-unittest-result-v1" and all(
                type(counts.get(key)) is int and counts[key] >= 0 for key in COUNT_KEYS
            )
            entry.update(counts=counts, skipped_tests=bool(counts.get("skipped")))
            entry["ok"] = (
                entry["ok"]
                and valid
                and stats.get("ok") is True
                and counts["tests"] > 0
                and not any(counts[key] for key in ("failures", "errors", "skipped", "unexpected_successes"))
            )
        except (OSError, ValueError, KeyError) as error:
            entry.update(ok=False, result_error=str(error))
    print(label + ": " + ("passed" if entry["ok"] else "FAILED"), flush=True)
    if not entry["ok"]:
        print(content[-6000:], flush=True)
    return entry


def combine_workers(workers, logs):
    """Require disjoint executions covering the same complete inventory on every worker."""
    entry = {
        "name": "unittests",
        "ok": False,
        "workers": workers,
        "skipped_tests": any(worker["skipped_tests"] for worker in workers),
    }
    if not all(worker["ok"] for worker in workers):
        return entry
    ids = []
    inventories = []
    for worker in workers:
        stats = json.loads((logs / (worker["name"] + ".json")).read_text("utf8"))
        executed = stats.get("executed_ids")
        if (
            not isinstance(executed, list)
            or len(executed) != worker["counts"]["tests"]
            or not all(isinstance(name, str) and name for name in executed)
        ):
            return dict(entry, result_error="missing or invalid executed test IDs")
        ids.extend(executed)
        inventories.append(stats.get("discovery_sha256"))
    digest = fingerprint(sorted(ids))
    if len(set(ids)) != len(ids) or any(value != digest for value in inventories):
        return dict(entry, result_error="duplicate, missing or inconsistent test selection")
    counts = {key: sum(worker["counts"][key] for worker in workers) for key in COUNT_KEYS}
    write_json(
        logs / "unittests.json",
        {
            "format": "pc98-unittest-result-v1",
            "ok": True,
            "counts": counts,
            "discovery_sha256": digest,
            "executed_ids": ids,
        },
    )
    return dict(entry, ok=True, counts=counts, discovery_sha256=digest)


def run_tests(runner, logs, pattern, jobs=1, *, start="tests"):
    command = runner + ["scripts/run_unittests.py", "--start", str(start), "--pattern", pattern]
    stats = logs / "unittests.json"
    if jobs == 1:
        return run_command("unittests", command + ["--report", str(stats)], logs, unittest_report=stats)

    def worker(index):
        label = f"unittests-{index + 1}"
        report = logs / (label + ".json")
        args = ["--report", str(report), "--shard", str(index), str(jobs)]
        return run_command(label, command + args, logs, unittest_report=report)

    stats.unlink(missing_ok=True)
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        entries = list(pool.map(worker, range(jobs)))
    combined = combine_workers(entries, logs)
    combined["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    if "result_error" in combined:
        print(combined["result_error"], flush=True)
    return combined


def run_sequence(python, logs, steps):
    """Stop before consuming missing or partial outputs from an earlier command."""
    results = []
    for name, command in steps:
        entry = run_command(name, python + command, logs)
        results.append(entry)
        if not entry["ok"]:
            break
    return results


def acceptance_checks(python, logs):
    with tempfile.TemporaryDirectory(prefix="pc98-full-") as folder:
        root = Path(folder)
        native = root / "native"
        release = root / "release"
        return run_sequence(
            python,
            logs,
            [
                ("quality", ["scripts/check_quality.py"]),
                ("dependencies", ["-m", "pip", "check"]),
                ("example", ["scripts/run_example.py", "--out", str(root / "example")]),
                ("build-native", ["scripts/build_native.py", "--out", str(native)]),
                (
                    "check-native",
                    ["scripts/check_native.py", "--native-manifest", str(native / "package" / "native-manifest.json")],
                ),
                ("build-release", ["scripts/build_release.py", "--out", str(release)]),
                ("verify-release", ["scripts/build_release.py", "--verify-dir", str(release)]),
            ],
        )


def integration_checks(python, logs, jobs, coverage_file, merge_coverage):
    runner = python
    if coverage_file is not None:
        coverage_file.parent.mkdir(parents=True, exist_ok=True)
        for previous in coverage_file.parent.glob(".coverage*"):
            if previous.is_file():
                previous.unlink()
        runner = python + [
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            "--data-file",
            str(coverage_file),
            "--rcfile",
            str(ROOT / "pyproject.toml"),
        ]
    results = [run_tests(runner, logs, "test_*.py", jobs)]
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
            ("install-smoke", ["scripts/install.py", "install", "--target", str(target), "--garbro", "off"]),
            ("verify-install", ["scripts/install.py", "verify", "--target", str(target)]),
            (
                "installed-example",
                ["scripts/run_example.py", "--skills-dir", str(target), "--out", str(Path(temp) / "演示 output")],
            ),
            ("uninstall-smoke", ["scripts/install.py", "uninstall", "--target", str(target)]),
        ]
        results.extend(run_sequence(python, logs, steps))
    if coverage_file is not None:
        # Discovery imports tests. Also check the standalone help entry points.
        paths = [
            path
            for path in sorted((ROOT / "tests").glob("test_*.py"))
            if "unittest.main(" in path.read_text(encoding="utf8")
        ]

        def help_check(path):
            return run_command(path.stem + "-help", runner + [str(path), "--help"], logs)

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            results.extend(pool.map(help_check, paths))
        commands = [
            (
                "coverage-combine",
                [
                    "combine",
                    "--data-file",
                    str(coverage_file),
                    "--keep",
                    str(coverage_file.parent),
                    *map(str, merge_coverage),
                ],
            ),
            (
                "coverage-json",
                ["json", "--data-file", str(coverage_file), "-o", str(coverage_file.parent / "coverage.json")],
            ),
            (
                "coverage-xml",
                ["xml", "--data-file", str(coverage_file), "-o", str(coverage_file.parent / "coverage.xml")],
            ),
        ]
        results.extend(run_sequence(python + ["-m", "coverage"], logs, commands))
    return results


def _check_settings(tier: str | None, jobs: int | None, coverage: bool) -> int:
    if tier is not None and tier not in TIERS:
        raise ValueError(f"unknown check tier: {tier}")
    if tier == "fast" and coverage:
        raise ValueError("fast tests cannot supply whole-repository coverage")
    if jobs is None:
        jobs = min(4, os.cpu_count() or 1) if tier in ("integration", "full") else 1
    if not 1 <= jobs <= len(list((ROOT / "tests").glob("test_*.py"))) or (tier == "fast" and jobs != 1):
        raise ValueError("choose 1 worker for fast checks or 1 to the number of test modules otherwise")
    return jobs


def _coverage_result(result: dict[str, Any], folder: Path, *, exact: bool, require_reports: bool) -> bool:
    summary = folder / "coverage.json"
    totals = {}
    if summary.is_file():
        totals = json.loads(summary.read_text(encoding="utf-8"))["totals"]
        result["coverage"] = {"totals": totals}
    measured = totals.get("num_statements", 0) > 0 and totals.get("num_branches", 0) > 0
    if exact:
        complete = measured and totals.get("missing_lines") == 0 and totals.get("missing_branches") == 0
        result["full_python_coverage"] = complete
        if not complete:
            return False
    if require_reports and (not measured or not (folder / "coverage.xml").is_file()):
        result["error"] = "Missing coverage measurements or XML report"
        print(result["error"], file=sys.stderr)
        return False
    return True


def check(report, coverage=False, *, require_full=False, merge_coverage=(), tier=None, jobs=None):
    started = time.perf_counter()
    coverage = coverage or require_full or bool(merge_coverage) or tier == "full"
    jobs = _check_settings(tier, jobs, coverage)

    report = Path(report).resolve()
    logs = report.parent / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    python = [sys.executable, "-X", "utf8", "-B"]
    result: dict[str, Any] = {
        "tier": tier or "integration",
        "jobs": jobs,
        "python": sys.version.split()[0],
        "platform": sys.platform,
    }

    def finish(ok):
        result.update(ok=ok, elapsed_seconds=round(time.perf_counter() - started, 3))
        write_json(report, result)
        return ok

    if tier == "fast":
        tests = run_tests(python, logs, "fast_suite.py")
        result["checks"] = [tests]
        return finish(tests["ok"])
    result["structure"] = validate(ROOT)
    if not result["structure"]["ok"]:
        return finish(False)
    revision = None
    if tier == "full":
        revision = source_git(ROOT)
        result["source_git"] = revision
        if revision and revision["dirty"]:
            result["error"] = (
                "Native and release checks require committed changes. Use --tier integration while editing."
            )
            print(result["error"], file=sys.stderr)
            return finish(False)
        for output in ("coverage.json", "coverage.xml"):
            (report.parent / "coverage" / output).unlink(missing_ok=True)
    coverage_file = report.parent / "coverage" / ".coverage" if coverage else None
    results = integration_checks(python, logs, jobs, coverage_file, merge_coverage)
    result["checks"] = results
    ok = all(r["ok"] for r in results)
    if coverage_file is not None:
        ok = _coverage_result(result, coverage_file.parent, exact=require_full, require_reports=tier == "full") and ok
    if tier == "full" and ok:
        results.extend(acceptance_checks(python, logs))
        ok = all(r["ok"] for r in results)
        if source_git(ROOT) != revision:
            result["error"] = "Source revision changed during acceptance"
            print(result["error"], file=sys.stderr)
            ok = False
    return finish(ok)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tier",
        choices=TIERS,
        help="fast: in-process subset; integration: all tests and install; full: coverage, native and release",
    )
    parser.add_argument(
        "--jobs", type=int, help="Test processes (integration and full use up to 4, legacy and fast use 1)"
    )
    parser.add_argument("--report", type=Path, help="JSON report path (defaults to a separate directory per tier)")
    parser.add_argument(
        "--coverage",
        action="store_true",
        help="Write repository Python line and branch coverage JSON/XML (development dependencies required)",
    )
    parser.add_argument("--require-full", action="store_true", help="Fail for any uncovered Python line or branch")
    parser.add_argument(
        "--merge-coverage",
        type=Path,
        action="append",
        default=[],
        help="Also combine an independent platform or native differential coverage.py database",
    )
    args = parser.parse_args()
    coverage = args.coverage or args.require_full or bool(args.merge_coverage)
    report = args.report or ROOT / ".artifacts" / "checks" / (args.tier or "") / "report.json"
    try:
        ok = check(
            report,
            tier=args.tier,
            jobs=args.jobs,
            coverage=coverage,
            require_full=args.require_full,
            merge_coverage=args.merge_coverage,
        )
    except ValueError as error:
        parser.error(str(error))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
