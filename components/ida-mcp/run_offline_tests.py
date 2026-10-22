#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run reviewed offline tests on a disposable copy, never against a live IDA."""
import argparse
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent


def run(report):
    report = Path(report).resolve()
    selections = json.loads((ROOT / "offline-tests.json").read_text(encoding="utf-8"))
    if selections.get("format") != "ida-mcp-offline-tests-v1" or not selections.get("nodes"):
        raise ValueError("invalid offline test selection")
    report.parent.mkdir(parents=True, exist_ok=True)
    log_path = report.with_suffix(".log")
    xml_path = report.with_suffix(".xml")
    packages = {}
    for package in ("fastmcp", "mcp", "starlette", "pytest"):
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            packages[package] = None
    with tempfile.TemporaryDirectory(prefix="ida-mcp-offline-") as temporary:
        work = Path(temporary) / "source"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            ".git", ".artifacts", "__pycache__", ".pytest_cache", ".venv*", "dist", "build", "*.pyc", "*.exe", "*.dll"))
        env = {key: value for key, value in os.environ.items() if not key.startswith("IDAMCP_")}
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        env.pop("PYTHONPATH", None)
        env.pop("PYTEST_ADDOPTS", None)
        local_xml = Path(temporary) / "results.xml"
        process = subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "pytest", "-q", "-o", "addopts=",
                                  "--basetemp", str(Path(temporary) / "pytest"), "--junitxml", str(local_xml),
                                  *selections["nodes"]], cwd=work, env=env, capture_output=True, encoding="utf-8")
        output = process.stdout + process.stderr
        log_path.write_text(output, encoding="utf-8", newline="\n")
        counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        if local_xml.exists():
            shutil.copyfile(local_xml, xml_path)
            for suite in ET.parse(local_xml).getroot().iter("testsuite"):
                for key in counts:
                    counts[key] += int(suite.get(key, "0"))
        result = {"ok": process.returncode == 0 and counts["tests"] > 0 and not any(counts[key] for key in ("failures", "errors", "skipped")),
                  "exit_code": process.returncode, "counts": counts, "python": sys.version.split()[0], "platform": sys.platform,
                  "packages": packages, "log": str(log_path),
                  "scope": "Explicit offline tests with fake IDA/backends; no live database, plugin installation or native IDA validation."}
        report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(output[-10000:] if not result["ok"] else output[-1500:])
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result["ok"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path.cwd() / ".artifacts/ida-mcp-check/report.json")
    args = parser.parse_args()
    return 0 if run(args.report) else 1


if __name__ == "__main__":
    raise SystemExit(main())
