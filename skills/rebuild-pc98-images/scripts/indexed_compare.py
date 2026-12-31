#!/usr/bin/env python3
"""Compare indexed pixels, palette, transparency and visible RGBA independently."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.graphics import Frame as Frame
from pc98_toolkit.graphics import compare_frames as compare_frames
from pc98_toolkit.graphics import pixel_difference as pixel_difference
from pc98_toolkit.graphics import prepare_output
from pc98_toolkit.io import CLI_ERRORS


def load_frame(path):
    from PIL import Image

    path = Path(path)
    # PNG/BMP must retain their palette. RGB screenshots belong to a separately declared comparison.
    with Image.open(path) as image:
        image.load()
        if image.mode != "P":
            raise ValueError("indexed comparison requires a P-mode image")
        raw_palette = image.getpalette("RGB")
        if not raw_palette:
            raise ValueError("image has no palette")
        transparency = image.info.get("transparency")
        if isinstance(transparency, bytes):
            zeros = [i for i, a in enumerate(transparency) if a == 0]
            if len(zeros) > 1 or any(a not in (0, 255) for a in transparency):
                raise ValueError("multiple/partial alpha requires an explicit project adapter")
            transparency = zeros[0] if zeros else None
        if transparency is not None and type(transparency) is not int:
            raise ToolkitError("invalid indexed transparency")
        palette = tuple((raw_palette[i], raw_palette[i + 1], raw_palette[i + 2]) for i in range(0, len(raw_palette), 3))
        return Frame(image.width, image.height, image.tobytes(), palette, transparency).validate()


def main():
    p = ConfiguredParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--previews", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--png-compress-level", type=int, choices=range(10), default=6)
    a = configured_args(p, "rebuild-pc98-images", "indexed_compare.py")
    try:
        out_resolved = a.out_dir.resolve()
        protected = {a.before.resolve(), a.after.resolve()}
        if out_resolved in protected or any(x.is_relative_to(out_resolved) for x in protected):
            raise ValueError("out_dir must not overwrite input images")
        before, after = load_frame(a.before), load_frame(a.after)
        report = compare_frames(before, after)
        report["inputs"] = [
            {"path": str(x.resolve()), "sha256": hashlib.sha256(x.read_bytes()).hexdigest()}
            for x in (a.before, a.after)
        ]
        prepare_output(a.out_dir, a.previews)
        from PIL import Image

        if a.previews:
            for name, frame in [("before", before), ("after", after)]:
                preview = Image.new("RGBA", (frame.width, frame.height))
                preview.putdata(frame.rgba())
                preview.save(a.out_dir / (name + ".png"), compress_level=a.png_compress_level)
        report["run_options"] = {"previews": a.previews, "png_compress_level": a.png_compress_level}
        (a.out_dir / "comparison.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["identical"] else 1
    except CLI_ERRORS as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
