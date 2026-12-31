# SPDX-License-Identifier: GPL-2.0-only
"""Measure public calls in alternating order, never time generation, hashing or profiling."""

from __future__ import annotations

import argparse
import cProfile
import hashlib
import json
import os
import platform
import pstats
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def signature(obj):
    return hashlib.sha256(obj if isinstance(obj, bytes) else repr(obj).encode()).hexdigest()


def measure(case, modes, quick):
    from migration_cases import workload
    from pc98_toolkit import native

    os.environ["PC98_BACKEND"] = "python"
    inputs, action = workload(case)
    rows: dict[str, Any] = {mode: dict(ms=[]) for mode in modes}
    baseline = None
    warmup, count = (0, 1) if quick else (3, 11)
    for i in range(warmup + count):
        for mode in modes if i % 2 == 0 else modes[::-1]:
            os.environ["PC98_BACKEND"] = mode
            native._used.clear()
            start = time.perf_counter_ns()
            value = action()
            elapsed = (time.perf_counter_ns() - start) / 1e6
            if baseline is None:
                baseline = value
            if value != baseline:
                raise RuntimeError(f"output mismatch in {case} {mode}")
            row = rows[mode]
            used = sorted(native.used_capabilities())
            if row.setdefault("used", used) != used:
                raise RuntimeError(f"backend changed during {case}")
            if i >= warmup:
                row["ms"].append(elapsed)
    for row in rows.values():
        row.update(median_ms=statistics.median(row["ms"]), worst_ms=max(row["ms"]))
    os.environ["PC98_BACKEND"] = "python"
    profile = cProfile.Profile()
    profile.runcall(action)
    stats: Any = pstats.Stats(profile)
    top = sorted(stats.stats.items(), key=lambda p: -p[1][2])[:8]
    return dict(
        input=signature(inputs),
        output=signature(baseline),
        results=rows,
        self_percent={
            f"{Path(key[0]).name}:{key[1]}:{key[2]}": round(100 * v[2] / stats.total_tt, 2) for key, v in top
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        sys.path[:0] = [
            str(args.worker / "pc98-runtime"),
            str(args.worker / "build-pc98-fonts/assets"),
            str(ROOT / "tests"),
            *(str(p) for p in args.worker.glob("*/scripts")),
        ]
        modes = ["python", "native"] if args.manifest else ["python"]
        result = {}
        for case in args.cases:
            result[case] = row = measure(case, modes, args.quick)
            print(case, {k: round(v["median_ms"], 3) for k, v in row["results"].items()}, flush=True)
            args.out.write_text(json.dumps(result), encoding="utf8")
        return
    import install
    from bundle import read_json, source_git, write_json

    with tempfile.TemporaryDirectory(prefix="pc98-entries-") as tmp:
        skills = ROOT / "skills"
        if args.manifest:
            skills = Path(tmp) / "skills"
            install.install(ROOT, skills, native_manifest=args.manifest.resolve())
            if not install.verify(skills)["ok"]:
                raise RuntimeError("invalid staged installation")
        report = Path(tmp) / "entries.json"
        subprocess.run(
            [sys.executable, "-I", "-B", __file__, *sys.argv[1:], "--worker", skills, "--out", report], check=True
        )
        write_json(
            args.out,
            dict(
                source=source_git(ROOT),
                extension=read_json(args.manifest) if args.manifest else None,
                python=sys.version,
                cpu=platform.processor(),
                quick=args.quick,
                seed=98,
                cases=read_json(report),
            ),
        )


if __name__ == "__main__":
    main()
