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

def run_command(label, command, logs):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    content = result.stdout + result.stderr
    (logs / (label + ".txt")).write_text(content, encoding="utf-8")
    skipped = "skipped=" in content or "... skipped " in content
    entry = {"name": label, "exit_code": result.returncode, "skipped_tests": skipped, "ok": result.returncode == 0 and not skipped}
    print(label + ": " + ("passed" if entry["ok"] else "FAILED"), flush=True)
    if not entry["ok"]:
        print(content[-6000:], flush=True)
    return entry

def check(report):
    report = Path(report).resolve()
    logs = report.parent / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    structure = validate(ROOT)
    if not structure["ok"]:
        write_json(report, {"ok": False, "structure": structure})
        return False
    python = [sys.executable, "-X", "utf8", "-B"]
    tests = [
        ("pc98-integration", ["-m", "unittest", "discover", "-s", "skills/build-pc98-release/scripts", "-p", "test_pc98_suite.py", "-v"]),
        ("ne-audits", ["-m", "unittest", "discover", "-s", "skills/build-pc98-ne-toolchain/tests", "-p", "test_ne_tools.py", "-v"]),
        ("review-ledger", ["-m", "unittest", "discover", "-s", "skills/localize-game-text-two-pass/scripts", "-p", "test_audit_review_ledger.py", "-v"]),
        ("font-canvas", ["-m", "unittest", "discover", "-s", "skills/compose-native-font-canvas/scripts", "-p", "test_font_canvas.py", "-v"]),
        ("distribution", ["-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"]),
        ("compression", ["skills/game-compression-codecs/scripts/lzss_toolkit.py", "selftest"]),
        ("font-adapter", ["skills/build-pc98-fonts/scripts/font_container_adapter.py", "self-test"]),
        ("wqy-sources", ["skills/build-pc98-release/scripts/package_gpl_release.py", "verify"]),
    ]
    results = [run_command(name, python + command, logs) for name, command in tests]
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
    result = {"ok": all(r["ok"] for r in results), "python": sys.version.split()[0], "platform": sys.platform, "structure": structure, "checks": results, "scope": "Source tools, synthetic fixtures and installer behavior; no native game/emulator verification."}
    write_json(report, result)
    return result["ok"]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts" / "checks" / "report.json")
    args = parser.parse_args()
    return 0 if check(args.report) else 1

if __name__ == "__main__":
    raise SystemExit(main())
