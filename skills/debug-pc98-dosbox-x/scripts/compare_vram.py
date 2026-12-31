#!/usr/bin/env python3
"""Compare a verified 640x400 four-plane PC-98 graphics-page capture."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.graphics import Frame, compare_frames, decode_planar, pixel_difference, prepare_output
from pc98_toolkit.io import CLI_ERRORS

decode = decode_planar

WIDTH, HEIGHT, STRIDE, PLANE_BYTES = 640, 400, 80, 0x8000


def palette_rgb(raw, fmt):
    if len(raw) != 48:
        raise ValueError("Expected exactly 48 palette bytes")
    if fmt == "brg4-planar":
        if max(raw) > 15:
            raise ValueError("brg4-planar requires 4-bit channels in B[16], R[16], G[16] order")
        return bytes(raw[i + offset] * 17 for i in range(16) for offset in [16, 32, 0])
    if fmt == "rgb8-interleaved":
        return raw
    raise ValueError("Unsupported palette format")


def png(pixels, palette, compress_level=9):
    from PIL import Image

    image = Image.frombytes("P", (WIDTH, HEIGHT), pixels)
    image.putpalette(list(palette))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", compress_level=compress_level)
    return buffer.getvalue()


def difference(left, right):
    return pixel_difference(left, right, WIDTH, HEIGHT)


def compare(
    before,
    after,
    palette_format,
    out_dir,
    vram_name="CGVRAM.BIN",
    palette_name="CGPAL.BIN",
    previews=True,
    png_compress_level=9,
):
    before, after, out_dir = Path(before), Path(after), Path(out_dir)
    out_resolved = out_dir.resolve()
    protected = {before.resolve(), after.resolve()}
    if out_resolved in protected or any(p.is_relative_to(out_resolved) for p in protected):
        raise ValueError("out_dir must not overwrite input capture directories")
    frames = []
    for folder in [before, after]:
        raw = (folder / vram_name).read_bytes()
        pal = (folder / palette_name).read_bytes()
        pixels = decode(raw)
        rgb = palette_rgb(pal, palette_format)
        frames.append({"raw": raw, "palette": pal, "pixels": pixels, "rgb_palette": rgb})
    a, b = frames
    frames_common = [
        Frame(WIDTH, HEIGHT, f["pixels"], tuple(tuple(f["rgb_palette"][i : i + 3]) for i in range(0, 48, 3)))
        for f in frames
    ]
    shared = compare_frames(*frames_common)
    indices = shared["pixel_indices"]
    rgb_difference = shared["visible_rgba"]
    palette_equal = a["palette"] == b["palette"]
    report = {
        "ok": True,
        "identical": indices["count"] == 0 and palette_equal,
        "visible_rgb_identical": rgb_difference["count"] == 0,
        "pixel_indices": indices,
        "rgb_pixels": rgb_difference,
        "palette_equal": palette_equal,
        "palette_changed_byte_offsets": [i for i in range(48) if a["palette"][i] != b["palette"][i]],
        "raw_vram_equal": a["raw"] == b["raw"],
        "palette_format": palette_format,
        "geometry": {"width": WIDTH, "height": HEIGHT, "stride": STRIDE, "plane_bytes": PLANE_BYTES},
        "inputs": [
            {
                "folder": str(folder.resolve()),
                "vram_sha256": hashlib.sha256(f["raw"]).hexdigest(),
                "palette_sha256": hashlib.sha256(f["palette"]).hexdigest(),
                "pixels_sha256": hashlib.sha256(f["pixels"]).hexdigest(),
            }
            for folder, f in zip([before, after], frames, strict=True)
        ],
        "run_options": {"previews": previews, "png_compress_level": png_compress_level},
    }
    prepare_output(out_dir, previews)
    if previews:
        for label, frame in zip(["before", "after"], frames, strict=True):
            (out_dir / (label + ".png")).write_bytes(png(frame["pixels"], frame["rgb_palette"], png_compress_level))
    (out_dir / "comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--palette-format", choices=["brg4-planar", "rgb8-interleaved"], required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--vram-name", default="CGVRAM.BIN")
    parser.add_argument("--palette-name", default="CGPAL.BIN")
    parser.add_argument("--previews", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--png-compress-level", type=int, choices=range(10), default=9)
    args = configured_args(parser, "debug-pc98-dosbox-x", "compare_vram.py")
    try:
        report = compare(
            args.before,
            args.after,
            args.palette_format,
            args.out_dir,
            args.vram_name,
            args.palette_name,
            args.previews,
            args.png_compress_level,
        )
    except CLI_ERRORS as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
