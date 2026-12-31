# SPDX-License-Identifier: GPL-2.0-only
"""Instrument the C++ core, CPython module and CTest with Clang source coverage."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

from bundle import ROOT, write_json
from pc98_toolkit import native

COMPONENT = ROOT / "components/pc98-native"


def require_full(report, sources):
    (units,) = report["data"]
    measured = {Path(item["filename"]).resolve() for item in units["files"]}
    missing = set(sources) - measured
    if missing:
        raise ValueError(f"Missing translation units: {sorted(missing)}")
    for key in ("lines", "branches"):
        counts = units["totals"][key]
        print(f"{key}: {counts['covered']}/{counts['count']}")
        if not counts["count"] or counts["covered"] != counts["count"]:
            raise ValueError(f"incomplete native {key} coverage")


def collect(work, suffix):
    import pybind11

    build = work / "build"
    env = dict(os.environ, CXX=f"clang++{suffix}", LLVM_PROFILE_FILE=str(work / "%m-%p.profraw"))

    def run(*args):
        subprocess.run(args, env=env, cwd=ROOT, check=True)

    run(
        "cmake",
        "-S",
        COMPONENT,
        "-B",
        build,
        "-G",
        "Ninja",
        "-DCMAKE_BUILD_TYPE=Debug",
        "-DCMAKE_CXX_FLAGS=-fprofile-instr-generate -fcoverage-mapping",
        "-DPython_EXECUTABLE=" + sys.executable,
        "-Dpybind11_DIR=" + pybind11.get_cmake_dir(),
    )
    run("cmake", "--build", build, "--parallel", "4")
    run("ctest", "--test-dir", build, "--output-on-failure", "--no-tests=error")
    binary = Path((build / "extension.txt").read_text("utf-8").splitlines()[0])
    # The coverage build is isolated, never an installable release.
    skills = work / "skills"
    shutil.copytree(ROOT / "skills", skills, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so", "*.pyd"))
    package = skills / "pc98-runtime/pc98_toolkit"
    shutil.copy2(binary, package / native.FILENAME)
    write_json(
        package / native.MANIFEST,
        dict(format="pc98-native-v1", api=native.API, filename=native.FILENAME, platform=sysconfig.get_platform()),
    )
    run(sys.executable, "-I", "-B", COMPONENT / "differential.py", skills)
    profile = work / "native.profdata"
    run(f"llvm-profdata{suffix}", "merge", "-sparse", *sorted(work.glob("*.profraw")), "-o", profile)
    sources = sorted(COMPONENT.glob("*.cpp"))
    args = [
        "-instr-profile=" + str(profile),
        build / "core_test",
        "-object",
        binary,
        *sources,
        *sorted(COMPONENT.glob("*.hpp")),
    ]
    run(f"llvm-cov{suffix}", "report", *args)
    return json.loads(subprocess.check_output([f"llvm-cov{suffix}", "export", *args], env=env, cwd=ROOT)), sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suffix", default="", help="Tool version suffix, e.g. --suffix=-19")
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts/native/llvm-coverage.json")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="pc98-native-coverage-") as temp:
        report, sources = collect(Path(temp).resolve(), args.suffix)
    write_json(args.report, report)
    require_full(report, sources)


if __name__ == "__main__":
    main()
