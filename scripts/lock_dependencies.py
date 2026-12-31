#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Regenerate separate universal, hash-checked toolkit and native build dependency locks."""

import argparse
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component", choices=("all", "toolkit", "native"), default="all")
    parser.add_argument(
        "--upgrade", action="store_true", help="Explicitly allow updates within declared input constraints"
    )
    parser.add_argument("--uv", type=Path, help="Optional uv executable for bootstrapping the development environment")
    args = parser.parse_args()
    command = [str(args.uv.resolve())] if args.uv else [sys.executable, "-m", "uv"]
    if not args.uv and importlib.util.find_spec("uv") is None:
        executable = shutil.which("uv")
        if not executable:
            parser.error("install uv or supply --uv")
        command = [executable]
    inputs = []
    if args.component in ("all", "native"):
        inputs.append("components/pc98-native/requirements-build.in")
    if args.component in ("all", "toolkit"):
        inputs += ["requirements.in", "requirements-dev.in"]
    for source in inputs:
        output = str(Path(source).with_suffix(".lock"))
        options = [
            "--universal",
            "--python-version",
            "3.11",
            "--no-python-downloads",
            "--generate-hashes",
            "--no-header",
            "--no-annotate",
            "--quiet",
            "-o",
            output,
        ]
        if args.upgrade:
            options.append("--upgrade")
        subprocess.run([*command, "pip", "compile", *options, source], cwd=ROOT, check=True)
        print("locked " + source, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
