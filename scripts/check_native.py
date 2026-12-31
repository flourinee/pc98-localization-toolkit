# SPDX-License-Identifier: GPL-2.0-only
"""Run real flat deployment, forced native differential tests and recovery checks."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import install
from bundle import ROOT, read_json, write_json
from pc98_toolkit import native


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check(manifest, benchmark):
    with tempfile.TemporaryDirectory(prefix="pc98-native-") as folder:
        target = Path(folder) / "测试 skills"
        codec = ["game-compression-codecs"]
        script = target / codec[0] / "scripts/lzss_toolkit.py"
        runtime = target / "pc98-runtime"
        binary = runtime / "pc98_toolkit" / native.FILENAME

        def invoke(mode):
            subprocess.run(
                [sys.executable, "-B", str(script), "selftest"], check=True, env=dict(os.environ, PC98_BACKEND=mode)
            )

        install.install(ROOT, target, codec)
        require(not runtime.exists(), "standalone codec should have no runtime")
        invoke("auto")
        install.install(ROOT, target, codec, native_manifest=manifest)
        invoke("native")
        invoke("auto")
        require(install.verify(target)["ok"], "bad receipt")
        require(
            not install.install(ROOT, target, codec, native_manifest=manifest)["updated_components"],
            "redundant replacement",
        )
        require(install.install(ROOT, target, codec, dry_run=True)["remove_native"], "missing removal preview")
        with patch.object(install, "write_json", side_effect=OSError("injected receipt failure")):
            try:
                install.install(ROOT, target, codec)
            except OSError as exc:
                require(str(exc) == "injected receipt failure", str(exc))
            else:
                raise RuntimeError("receipt failure not exercised")
        require(binary.is_file() and install.verify(target)["ok"], "failed rollback")
        install.install(ROOT, target, codec)
        require(not binary.exists() and install.verify(target)["ok"], "failed Python downgrade")
        invoke("auto")
        package = Path(folder) / "invalid"
        shutil.copytree(manifest.parent, package)
        for field in ("platform", "api", "filename", "sha256", "source_git", "capabilities"):
            data = read_json(manifest)
            data[field] = "wrong"
            write_json(package / native.MANIFEST, data)
            try:
                install.install(ROOT, target, codec, native_manifest=package / native.MANIFEST)
            except ValueError:
                require(not binary.exists() and install.verify(target)["ok"], "failed staging changed deployment")
            else:
                raise RuntimeError("accepted bad " + field)
        install.install(ROOT, target, native_manifest=manifest, garbro="off")
        subprocess.run(
            [sys.executable, "-I", "-B", str(ROOT / "components/pc98-native/differential.py"), str(target)], check=True
        )
        if benchmark:
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "scripts/benchmark_native.py"),
                    "--skills-dir",
                    str(target),
                    "--compare",
                    "--report",
                    str(benchmark),
                ],
                check=True,
            )
        with binary.open("ab") as stream:
            stream.write(b"changed")
        require(not install.verify(target)["ok"], "undetected binary drift")
        invoke("python")
        try:
            install.probe_runtime(runtime)
        except ValueError as exc:
            require("hash mismatch" in str(exc), str(exc))
        else:
            raise RuntimeError("self-test accepted a modified binary")
        install.uninstall(target, force=True)
        require(not runtime.exists(), "orphaned native runtime")
    print("Native deployment, differential tests, drift and rollback OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-manifest", type=Path, default=ROOT / ".artifacts/native/package" / native.MANIFEST)
    parser.add_argument("--benchmark", type=Path, help="Also compare full workloads, writing this JSON report")
    args = parser.parse_args()
    check(args.native_manifest.absolute(), args.benchmark)
