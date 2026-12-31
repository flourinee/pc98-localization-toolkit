#!/usr/bin/env python3
"""Check capture comparisons, preflight rejection, and optionally real DOS I/O."""

import argparse
import copy
import json
import struct
from pathlib import Path
from typing import Any

import compare_vram as comparison
import run_probe as runner


def require_error(fn, kind):
    try:
        fn()
    except kind:
        return
    raise AssertionError(f"Expected {kind.__name__}")


def dos_writer():
    # Small original test COM: create DONE.BIN, write PC98, close, exit.
    # No game data, sound driver, machine-specific device writes or dependencies.
    code = bytearray.fromhex("ba000031c9b43ccd2189c3ba0000b90400b440cd21b43ecd21b8004ccd21")
    name_offset = len(code) + 0x100
    code += b"DONE.BIN\0"
    data_offset = len(code) + 0x100
    code += b"PC98"
    struct.pack_into("<H", code, 1, name_offset)
    struct.pack_into("<H", code, 12, data_offset)
    return bytes(code)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--emulator", type=Path)
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    checks = []
    raw = bytes(4 * comparison.PLANE_BYTES)
    palette = bytearray(48)
    palette[16 + 1] = 15  # index 1 is red in planar B/R/G.
    a, b = out / "a", out / "b"
    a.mkdir()
    b.mkdir()

    def put(folder, vram=raw, pal=palette):
        (folder / "CGVRAM.BIN").write_bytes(vram)
        (folder / "CGPAL.BIN").write_bytes(pal)

    def compare(label):
        return comparison.compare(a, b, "brg4-planar", out / label)

    put(a)
    put(b)
    report = compare("identical")
    assert report["identical"] and report["visible_rgb_identical"]
    checks.append("identical capture")
    changed = bytearray(raw)
    changed[0] = 0x80
    put(b, changed)
    report = compare("one-pixel")
    assert report["pixel_indices"] == {"count": 1, "bbox_inclusive": [0, 0, 0, 0]}
    assert report["rgb_pixels"]["count"] == 1
    checks.append("MSB orientation, plane weight, red palette channel and pixel bbox")
    planar = comparison.palette_rgb(bytes(palette), "brg4-planar")
    assert planar[3:6] == b"\xff\0\0"
    changed = bytearray(raw)
    changed[2 * comparison.PLANE_BYTES + 399 * 80 + 79] = 1
    pixels = comparison.decode(changed)
    assert pixels[-1] == 4 and sum(pixels) == 4
    checks.append("last visible pixel and third plane")
    unused_palette = bytearray(palette)
    unused_palette[15] = 1
    put(b, raw, unused_palette)
    report = compare("unused-palette")
    assert not report["identical"] and report["visible_rgb_identical"] and not report["palette_equal"]
    checks.append("unused palette difference is distinct from visible RGB change")
    changed = bytearray(raw)
    changed[comparison.PLANE_BYTES - 1] = 255
    put(b, changed)
    report = compare("offscreen")
    assert report["identical"] and not report["raw_vram_equal"]
    checks.append("offscreen VRAM is distinct from visible pixels")
    require_error(lambda: comparison.decode(raw[:-1]), ValueError)
    require_error(lambda: comparison.palette_rgb(bytes([16]) + bytes(47), "brg4-planar"), ValueError)
    compare("identical")
    require_error(lambda: comparison.compare(a, b, "brg4-planar", a), ValueError)
    checks.append("bad lengths, invalid 4-bit values, output overwrite and input protection")
    for path in ["../escape", "..\\escape", "C:\\escape", "/escape", "\\\\host\\share\\file"]:
        require_error(lambda path=path: runner.relative(path), ValueError)
    checks.append("relative path containment")

    if bool(args.emulator) != bool(args.font):
        raise ValueError("Supply both --emulator and --font, or neither")
    if args.emulator:
        game = out / "game"
        game.mkdir()
        (game / "PROBE.COM").write_bytes(dos_writer())
        plan: dict[str, Any] = {
            "entry": "PROBE.COM",
            "inputs": [{"source": "PROBE.COM", "sha256": runner.digest(game / "PROBE.COM")}],
            "font": {"mode": "bmp", "path": str(args.font.resolve()), "sha256": runner.digest(args.font)},
            "outputs": [{"path": "DONE.BIN", "bytes": 4}],
            "timeout_seconds": 15,
        }
        plan_path = out / "probe-plan.json"

        def job_for(label, value):
            plan_path.write_text(json.dumps(value), encoding="utf-8")
            ns = argparse.Namespace(plan=plan_path, game_dir=game, out_dir=out / label, emulator=args.emulator)
            return runner.preflight(ns)

        job = job_for("real-run", plan)
        assert not job["out"].exists()
        broken = copy.deepcopy(plan)
        broken["font"]["path"] = str(out / "missing.bmp")
        require_error(lambda: job_for("missing-font", broken), FileNotFoundError)
        broken = copy.deepcopy(plan)
        broken["inputs"][0]["sha256"] = "0" * 64
        require_error(lambda: job_for("wrong-hash", broken), ValueError)
        broken = copy.deepcopy(plan)
        broken["outputs"][0]["path"] = "probe.com"
        require_error(lambda: job_for("stale-output", broken), ValueError)
        checks.append("missing font, input hash mismatch and stale input/output overlap rejected before launch")
        job = job_for("real-run", plan)
        report = runner.run(job)
        assert report["ok"], report
        assert (job["out"] / "DONE.BIN").read_bytes() == b"PC98"
        require_error(lambda: job_for("real-run", plan), ValueError)
        report = runner.run(job_for("repeat-run", plan))
        assert report["ok"], report
        require_error(
            lambda: runner.preflight(
                argparse.Namespace(plan=plan_path, game_dir=game, out_dir=game, emulator=args.emulator)
            ),
            ValueError,
        )
        checks.append(
            "actual PC-98 DOS file output, font log, cleanup, stale output rejection, "
            "repeat run and game_dir protection"
        )
        (game / "SPIN.COM").write_bytes(b"\xeb\xfe")
        spin = copy.deepcopy(plan)
        spin["entry"] = "SPIN.COM"
        spin["inputs"] = [{"source": "SPIN.COM", "sha256": runner.digest(game / "SPIN.COM")}]
        spin["timeout_seconds"] = 5
        report = runner.run(job_for("timeout-run", spin))
        assert not report["ok"] and report["error"].startswith("TimeoutError:"), report
        assert report["stop_reason"] in ["terminated_owned_probe", "killed_owned_probe_after_termination_timeout"]
        checks.append("real timeout ends only the owned process and retains failure report")

    result = {"ok": True, "checks": checks, "real_emulator_tested": bool(args.emulator)}
    (out / "self-test.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
