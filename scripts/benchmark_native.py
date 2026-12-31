# SPDX-License-Identifier: GPL-2.0-only
"""Measure deterministic public API workloads in separate Python processes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CASES = ("compress", "decompress", "vram", "indexed", "pcm", "bitmap", "relocate", "diff", "diff-sparse", "diff-dense")


def prepare(path, case, quick):
    rng = random.Random(98)
    if case == "pcm":
        with wave.open(str(path), "wb") as stream:
            stream.setparams((2, 2, 44100, 0, "NONE", ""))
            block = rng.randbytes(44100 * 4)
            for _ in range(1 if quick else 180):
                stream.writeframesraw(block)
        return
    data = rng.randbytes(131072)
    if case in ("compress", "decompress"):
        data = (data[:2048] * 2 + bytes(1024) + data[2048:5120]) * 16
        if case == "decompress":
            sys.path.insert(0, str(ROOT / "skills/game-compression-codecs/scripts"))
            import lzss_toolkit as codec

            data = codec.compress(data, codec.Params())
    path.write_bytes(data)


def workload(skills, case, path, quick):
    sys.path[:0] = [str(skills / "pc98-runtime"), str(skills / "build-pc98-fonts/assets")]
    sys.path.extend(str(d) for d in skills.glob("*/scripts"))
    if case == "pcm":
        from audit_audio import scan_wav

        return lambda: scan_wav(path)
    data = path.read_bytes()
    if case in ("compress", "decompress"):
        import lzss_toolkit as z

        p = z.Params()
        if case == "compress":
            return lambda: z.compress(data, p)
        return lambda: z.decompress(data, 131072, p)
    if case in ("diff", "diff-sparse", "diff-dense"):
        from pc98_toolkit.binary import difference_runs

        left = data * (1 if quick else 8)
        right = bytearray(left)
        # One byte in every sixteenth page, every page (legacy), or every 64-byte line.
        for pos in range(0, len(left), {"diff-sparse": 65536, "diff": 4096, "diff-dense": 64}[case]):
            right[pos] ^= 1
        target = bytes(right)
        return lambda: difference_runs(left, target)
    if case == "relocate":
        from pc98_toolkit.native import relocate_fields

        fields = [(4 * i, 2, i, False, i % 2 == 0) for i in range(128 if quick else 32768)]
        return lambda: relocate_fields(data, fields)
    if case == "bitmap":
        from common.pc98_font import Bmp1Image, FontLayout, FontMap, slot_for_jis, verify_bmp

        layout = FontLayout("bench", 1024, 1024, 16, 16, 16, 16, 0, 0, 0, 0, 33, 96, 33, 96, "cp932")
        entries = tuple(
            slot_for_jis(layout, 33 + i % 64, 33 + i // 64).to_entry(chr(0x4E00 + i), "bench")
            for i in range(64 if quick else 1024)
        )
        mapping = FontMap(layout, entries, {}, {})
        before = Bmp1Image(bytearray(data), 0, 1024, -1024, 128, 1)
        after = Bmp1Image(bytearray(data), 0, 1024, -1024, 128, 1)
        after.data[0] ^= 1
        return lambda: verify_bmp(mapping, after, before)
    count = 1 if quick else 32
    if case == "vram":
        from compare_vram import decode

        def decode_batch():
            result = b""
            for _ in range(count):
                result = decode(data)
            return result

        return decode_batch
    from indexed_compare import Frame, compare_frames

    pixels = (data * 2)[:256000]
    palette = tuple((i, 0, i) for i in range(256))
    a = Frame(640, 400, pixels, palette)
    frames = [a, Frame(640, 400, pixels[::-1], palette), Frame(640, 400, pixels, palette, 0)]
    return lambda: [compare_frames(a, frames[(i + 1) % 3]) for i in range(count)]


def peak_bytes():
    if sys.platform == "win32":
        import ctypes as c

        # PROCESS_MEMORY_COUNTERS: DWORD cb, PageFaultCount, then 8 SIZE_T fields.
        class Counters(c.Structure):
            _fields_ = [("cb", c.c_uint32), ("faults", c.c_uint32), ("sizes", c.c_size_t * 8)]

        info = Counters()
        if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1), c.byref(info), c.sizeof(info)):
            raise c.WinError()
        return info.sizes[0]
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def worker(args):
    run = workload(args.skills_dir.resolve(), args.worker, args.input, args.quick)
    if os.environ["PC98_BACKEND"] == "native":
        # Cold loading and API validation count toward process time, not algorithm time.
        from pc98_toolkit.native import _extension

        _extension()
    start = time.perf_counter_ns()
    result = run()
    elapsed = time.perf_counter_ns() - start
    raw = result if isinstance(result, bytes) else json.dumps(result, sort_keys=True).encode()
    native = sys.modules.get("pc98_toolkit.native")
    used = sorted(native.used_capabilities()) if native else []
    if (os.environ["PC98_BACKEND"] == "native") != bool(used):
        raise RuntimeError("unexpected backend for " + args.worker)
    print(json.dumps([elapsed / 1e6, peak_bytes(), hashlib.sha256(raw).hexdigest(), used]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-dir", type=Path, default=ROOT / "skills")
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts/native/benchmark.json")
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--worker", choices=CASES, help=argparse.SUPPRESS)
    parser.add_argument("--input", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args)
        return
    from bundle import sha256, source_git, write_json

    manifest = args.skills_dir / "pc98-runtime/pc98_toolkit/native-manifest.json"
    report = dict(
        source=source_git(ROOT),
        platform=platform.platform(),
        cpu=platform.processor(),
        python=sys.version,
        quick=args.quick,
        cases={},
        build=json.loads(manifest.read_text("utf8")) if manifest.is_file() else None,
    )
    with tempfile.TemporaryDirectory() as folder:
        for case in args.case or CASES:
            path = Path(folder) / case
            prepare(path, case, args.quick)
            modes = ("python", "native") if args.compare else ("python",)
            rows: dict[str, dict[str, Any]] = {m: dict(kernel_ms=[], process_ms=[], peak_bytes=0) for m in modes}
            expected = None
            command = [
                sys.executable,
                "-B",
                __file__,
                "--skills-dir",
                str(args.skills_dir),
                "--worker",
                case,
                "--input",
                str(path),
            ]
            for i in range(-1 if args.quick else -3, 3 if args.quick else 11):
                for mode in modes[:: (-1 if i % 2 else 1)]:
                    start = time.perf_counter_ns()
                    output = subprocess.check_output(
                        command + (["--quick"] if args.quick else []), env=dict(os.environ, PC98_BACKEND=mode)
                    )
                    wall = (time.perf_counter_ns() - start) / 1e6
                    elapsed, peak, digest, used = json.loads(output)
                    if expected is not None and digest != expected:
                        raise ValueError(f"{case} output mismatch in {mode}")
                    expected = digest
                    if i < 0:
                        continue
                    row = rows[mode]
                    row["kernel_ms"].append(elapsed)
                    if i < 5:
                        row["process_ms"].append(wall)
                    row["peak_bytes"] = max(row["peak_bytes"], peak)
                    row["capabilities"] = used
            for record in rows.values():
                for kind in ("kernel_ms", "process_ms"):
                    record["median_" + kind] = statistics.median(record[kind])
            report["cases"][case] = dict(input=sha256(path), output=expected, results=rows)
            write_json(args.report, report)
            print(case, {k: round(v["median_kernel_ms"], 3) for k, v in rows.items()}, flush=True)


if __name__ == "__main__":
    main()
