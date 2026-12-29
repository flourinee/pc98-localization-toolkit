#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare hash-bound PC-98 checkpoints captured in DOSBox-X and NP21/W."""

from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path

from compare_vram import WIDTH, HEIGHT, decode, palette_rgb
from compare_event_traces import normalize, DEFAULT_IGNORED
from pc98_toolkit.binary import safe_relative_posix
from pc98_toolkit.graphics import pixel_difference
from pc98_toolkit.io import atomic_json, digest, protect_inputs
from pc98_toolkit.options import configured_args


def require(condition, message):
    if not condition:
        raise ValueError(message)


def capture(manifest, inputs):
    """Resolve only pinned, bounded local files. No emulator or guest code is run."""
    raw = manifest.read_bytes()
    inputs.append(manifest)
    spec = json.loads(raw.decode("utf-8-sig"))
    require(isinstance(spec, dict) and spec.get("format") == "pc98-route-capture-v1", "unknown capture schema")
    require(spec.get("engine") in ("dosbox-x", "np21w") and spec.get("scope") in ("natural", "diagnostic"),
            "unknown engine or scope")
    root = manifest.parent.resolve()

    def read(binding):
        require(isinstance(binding, dict) and isinstance(binding.get("path"), str), "missing capture binding")
        path = (root / safe_relative_posix(binding["path"])).resolve()
        require(path.is_relative_to(root) and path.stat().st_size <= 16777216, "capture outside root or too large")
        data = path.read_bytes()
        require(digest(data) == binding.get("sha256"), f"capture fingerprint mismatch: {path}")
        inputs.append(path)
        return data

    trail = json.loads(read(spec.get("trace")).decode("utf-8-sig"))
    require(isinstance(trail, dict) and trail.get("ok") is True
            and isinstance(trail.get("events"), list) and trail["events"]
            and all(isinstance(item, dict) and item.get("kind") for item in trail["events"]),
            "need a successful nonempty event trace")
    if "png" in spec:
        from PIL import Image
        require("vram" not in spec and "palette" not in spec, "ambiguous frame input")
        with Image.open(BytesIO(read(spec["png"])), formats=["PNG"]) as image:
            require(image.size == (WIDTH, HEIGHT), "need one unscaled 640x400 client capture")
            rgba = image.convert("RGBA")
            require(rgba.getchannel("A").getextrema() == (255, 255), "client capture must be opaque")
            rgb = image.convert("RGB").tobytes()
    else:
        pixels = decode(read(spec.get("vram")))
        palette = palette_rgb(read(spec.get("palette")), spec.get("palette_format"))
        colors = [palette[i:i+3] for i in range(0, 48, 3)]
        rgb = b"".join(colors[i] for i in pixels)
    for field in ("checkpoint", "build", "initial_state"):
        require(isinstance(spec.get(field), str) and spec[field].strip(), f"missing {field}")
    identity = {key: spec[key] for key in ("checkpoint", "build", "scope", "initial_state")}
    return dict(identity=identity, engine=spec["engine"], events=trail["events"], rgb=rgb, sha256=digest(raw))


def compare(before, after, *, compare_text=False, compare_addresses=False):
    require(before["identity"] == after["identity"], "checkpoint, build, initial state or route scope differ")
    require(before["engine"] != after["engine"], "expected one capture from each emulator")
    ignored = set() if compare_addresses else DEFAULT_IGNORED
    left, right = [normalize(item["events"], ignored, not compare_text) for item in (before, after)]
    common = min(len(left), len(right))
    first = next((i for i in range(common) if left[i] != right[i]), common if len(left) != len(right) else None)

    def pixels(data):
        return [data[i:i+3] for i in range(0, len(data), 3)]
    diff = pixel_difference(pixels(before["rgb"]), pixels(after["rgb"]), WIDTH, HEIGHT)
    return dict(format="pc98-route-comparison-v1", ok=first is None and diff["count"] == 0,
                identity=before["identity"], compare_text=compare_text, compare_addresses=compare_addresses,
                first_event_difference=first, event_counts=[len(left), len(right)], visible_rgb=diff,
                captures={item["engine"]: {"manifest_sha256": item["sha256"], "rgb_sha256": digest(item["rgb"])}
                          for item in (before, after)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--compare-addresses", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--compare-text", action=argparse.BooleanOptionalAction, default=False)
    args = configured_args(parser, "debug-pc98-dosbox-x", "compare_routes.py")
    try:
        inputs: list[Path] = []
        a, b = capture(args.before, inputs), capture(args.after, inputs)
        protect_inputs(args.report, inputs)
        report = compare(a, b, compare_text=args.compare_text, compare_addresses=args.compare_addresses)
        atomic_json(args.report, report)
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["ok"] else 1
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
