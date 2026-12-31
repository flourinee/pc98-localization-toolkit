# SPDX-License-Identifier: GPL-2.0-only
"""B7: separate cold fixture setup from offline, read-only candidate measurements."""

from __future__ import annotations

import cProfile
import hashlib
import json
import pstats
import statistics
import sys
import timeit
from typing import Any

from bundle import ROOT, source_git, write_json

sys.path.insert(0, str(ROOT / "tests"))
sys.path.extend(str(p) for p in (ROOT / "skills").glob("*/scripts"))

from disk_fixtures import fat_image
from disk_formats import parse_image
from helpers import ne_fixture as fixture
from ne_format import NEImage
from ne_scan import scan_native_strings
from pc98_disk import open_volume
from pc98_toolkit.binary import difference_runs
from pc98_toolkit.static_adapter import SpecAdapter
from pc98_toolkit.static_op_spec import load_spec
from pc98_toolkit.static_vm import execute


def measure(fn, repeat, functions):
    result = fn()
    samples = timeit.repeat(fn, number=repeat, repeat=7)
    profile = cProfile.Profile()
    profile.enable()
    for _ in range(repeat):
        fn()
    profile.disable()
    stats: Any = pstats.Stats(profile)
    times = {name: sum(value[2] for key, value in stats.stats.items() if key[2] == name) for name in functions}
    return dict(
        median_ms=statistics.median(samples) * 1000 / repeat,
        self_percent={k: round(100 * v / stats.total_tt, 2) for k, v in times.items()},
        result_sha256=hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
    )


def main():
    example = ROOT / "examples/static-interpreter"
    adapter = SpecAdapter(load_spec(example / "op-spec.json"))
    scene = (example / "SCENE.BIN").read_bytes()
    disk, facts = fat_image(kind="hdi", bits=16)
    image = parse_image(disk, facts["kind"])
    ne = fixture()
    a = bytes(1024 * 1024)
    b = bytearray(a)
    b[::4096] = bytes([1]) * 256
    candidate = bytes(b)

    def binary():
        return difference_runs(a, candidate, 0), hashlib.sha256(a).hexdigest(), hashlib.sha256(candidate).hexdigest()

    report = dict(
        vm=measure(
            lambda: execute(adapter, scene, initial_state={"choice": True}),
            500,
            ("execute", "evaluate", "decode_next", "snapshot"),
        ),
        ne=measure(lambda: scan_native_strings(NEImage(ne), "cp932"), 500, ("scan_native_strings", "_suffix")),
        fat=measure(lambda: open_volume(image).info(), 5, ("chain", "get_fat", "scan")),
        binary=measure(binary, 1, ("difference_runs", "make_run")),
    )
    print(json.dumps(report, indent=2))
    write_json(ROOT / ".artifacts/native/candidates.json", dict(source=source_git(ROOT), results=report))


if __name__ == "__main__":
    main()
