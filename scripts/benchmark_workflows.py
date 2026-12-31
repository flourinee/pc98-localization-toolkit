# SPDX-License-Identifier: GPL-2.0-only
"""B8. Time complete commands in clean processes, including publication, separately from public APIs."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import install
from benchmark_native import peak_bytes
from bundle import ROOT, read_json, sha256, source_git, write_json

sys.path.insert(0, str(ROOT / "tests"))
from migration_fixtures import SEED, prepare

# Use the actual entry point and runtime. Do not import the development runtime into the child.
COMMAND = """
import sys, runpy, atexit, os
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(sys.argv[0]))
@atexit.register
def result():
    module = sys.modules.get('pc98_toolkit.native')
    used = sorted(module.used_capabilities()) if module else []
    print('PC98', peak_bytes(), *used, file=sys.stderr)
runpy.run_path(sys.argv[0], run_name='__main__')
"""


def fingerprint(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): sha256(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def invoke(root, skills, command, code, backend):
    import inspect

    script, *params = command
    out = root / "out"
    if out.is_dir():
        shutil.rmtree(out)
    elif out.exists():
        out.unlink()
    args = [sys.executable, "-I", "-B", "-c", inspect.getsource(peak_bytes) + COMMAND, str(skills / script), *params]
    env = dict(os.environ, PC98_BACKEND=backend)
    start = time.perf_counter_ns()
    child = subprocess.run(args, cwd=root, env=env, capture_output=True)
    elapsed = (time.perf_counter_ns() - start) / 1e6
    log = child.stderr.decode(errors="replace").splitlines()
    if child.returncode != code or not log or not log[-1].startswith("PC98 "):
        raise ValueError((command, child.returncode, log))
    _, peak, *used = log[-1].split()
    files = fingerprint(out) if out.is_dir() else {"out": sha256(out)} if out.exists() else {}
    return elapsed, int(peak), used, dict(files=files, stdout=hashlib.sha256(child.stdout).hexdigest())


def series(samples):
    return dict(ms=samples, median_ms=statistics.median(samples), worst_ms=max(samples))


def measure(root, skills, case, modes, quick):
    command, code = prepare(root, case)
    inputs = fingerprint(root)
    sizes = sum((root / path).stat().st_size for path in inputs)
    rows: dict[str, Any] = {mode: dict(ms=[], peak_bytes=[]) for mode in modes}
    expected = None
    warmup, count = (0, 1) if quick else (3, 5)
    for i in range(warmup + count):
        for mode in modes if i % 2 == 0 else modes[::-1]:
            elapsed, memory, used, result = invoke(root, skills, command, code, mode)
            if expected is None:
                expected = result
            row = rows[mode]
            if result != expected or row.setdefault("used", used) != used:
                raise ValueError(f"{case} {mode} changed output or capabilities")
            if i >= warmup:
                row["ms"].append(elapsed)
                row["peak_bytes"].append(memory)
    for row in rows.values():
        row.update(series(row["ms"]))
        row["bytes_per_second"] = 1000 * sizes / row["median_ms"]
    return dict(command=command, code=code, inputs=inputs, output=expected, results=rows)


def cases(group):
    if group == "disc":
        return [
            f"disc-{n}-{start}-{origin}"
            for n in (512, 4096)
            for start, origin in [(0, "track"), (10, "track"), (10, "disc")]
        ]
    if group in ("qnt", "vsp", "pms8", "pms16"):
        patterns = ("random", "alpha") if group == "qnt" else ("flat", "stripe", "random")
        return [
            f"{group}-{w}-{pat}-{op}" for w in (320, 640) for pat in patterns for op in ("export", "original", "edited")
        ]
    if group == "binary":
        return ["diff-0-spread", "diff-512-pack", "diff-512-spread", "ne-0-pack", "ne-101-pack"]
    if group == "pages":
        return [f"build-{link}-{edit}-1024" for link in ("fan", "even") for edit in ("keep", "edit")] + [
            f"migrate-{n}" for n in (16, 256, 4096, 32768)
        ]
    return [group]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="+", help="disc, pages, binary, qnt, vsp, pms8, pms16 or a single case")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    modes = ["python", "native", "auto"] if args.manifest else ["python"]
    report: dict[str, Any] = dict(
        generator=1,
        seed=SEED,
        source=source_git(ROOT),
        python=sys.version,
        cpu=platform.processor(),
        platform=platform.platform(),
        quick=args.quick,
        cases={},
    )
    with tempfile.TemporaryDirectory(prefix="pc98-b8-") as tmp:
        skills = ROOT / "skills"
        if args.manifest:
            skills = Path(tmp) / "skills"
            install.install(ROOT, skills, native_manifest=args.manifest.resolve())
            if not install.verify(skills)["ok"]:
                raise RuntimeError("deployment verification failed")
            report["extension"] = read_json(skills / "pc98-runtime/pc98_toolkit/native-manifest.json")
        for group in args.case:
            for case in cases(group):
                with tempfile.TemporaryDirectory(dir=tmp) as folder:
                    row = measure(Path(folder), skills, case, modes, args.quick)
                    report["cases"][case] = row
                    print(
                        case,
                        {mode: (round(v["median_ms"], 2), v["used"]) for mode, v in row["results"].items()},
                        flush=True,
                    )
                    write_json(args.out, report)


if __name__ == "__main__":
    main()
