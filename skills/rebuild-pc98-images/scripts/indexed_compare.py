#!/usr/bin/env python3
"""Compare indexed pixels, palette, transparency and visible RGBA independently."""
from dataclasses import dataclass
import argparse
import hashlib
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args
from pc98_toolkit.io import CLI_ERRORS
from pc98_toolkit.native import resolve

_SKILLS = Path(__file__).resolve().parents[2]

@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    indices: bytes
    palette: tuple[tuple[int, int, int], ...]
    transparent_index: int | None = None

    def validate(self):
        if self.width <= 0 or self.height <= 0 or len(self.indices) != self.width * self.height:
            raise ValueError('invalid geometry or pixel count')
        if not 1 <= len(self.palette) <= 256 or any(len(c) != 3 or any(not 0 <= v <= 255 for v in c) for c in self.palette):
            raise ValueError('palette requires 1..256 RGB8 triples')
        if max(self.indices, default=0) >= len(self.palette):
            raise ValueError('pixel index outside palette')
        if self.transparent_index is not None and not 0 <= self.transparent_index < len(self.palette):
            raise ValueError('invalid transparent index')
        return self

    def rgba(self):
        return [(0,0,0,0) if i == self.transparent_index else (*self.palette[i], 255) for i in self.indices]

def pixel_difference(left, right, width, height):
    """Compare width*height pixels on each side, as established by the caller."""
    count, x0, y0, x1, y1 = 0, width, height, -1, -1
    for i, (a,b) in enumerate(zip(left,right)):
        if a != b:
            count += 1
            x,y = i % width, i // width
            x0,y0,x1,y1 = min(x0,x),min(y0,y),max(x1,x),max(y1,y)
    return {'count': count, 'bbox_inclusive': [x0,y0,x1,y1] if count else None}

def _colors(frame):
    # Transparent entries compare as zero irrespective of the hidden RGB value.
    return [0 if i == frame.transparent_index else (r << 24 | g << 16 | b << 8 | 255)
            for i, (r, g, b) in enumerate(frame.palette)]


def compare_frames(before, after):
    """Compare valid frames; loaders/Frame.validate establish pixel and palette shape."""
    if (before.width,before.height) != (after.width,after.height):
        raise ValueError('geometry differs; resampling/alignment must be explicit outside comparison')
    fn = resolve('compare_indexed', _SKILLS)
    if fn:
        differences = fn(bytes(before.indices), bytes(after.indices), before.width, before.height,
                         _colors(before), _colors(after))
        indices, rgba = (dict(count=count, bbox_inclusive=box) for count, box in differences)
    else:
        indices = pixel_difference(before.indices, after.indices, before.width, before.height)
        rgba = pixel_difference(before.rgba(), after.rgba(), before.width, before.height)
    changed = [i for i in range(max(len(before.palette),len(after.palette))) if (before.palette[i] if i < len(before.palette) else None) != (after.palette[i] if i < len(after.palette) else None)]
    transparency_equal = before.transparent_index == after.transparent_index
    return {'pixel_indices': indices, 'visible_rgba': rgba, 'palette_equal': not changed, 'palette_changed_indices': changed, 'transparency_equal': transparency_equal, 'visible_rgba_identical': not rgba['count'], 'identical': not indices['count'] and not changed and transparency_equal, 'geometry': {'width': before.width, 'height': before.height}}

def load_frame(path):
    from PIL import Image
    path = Path(path)
    # PNG/BMP must retain their palette. RGB screenshots belong to a separately declared comparison.
    with Image.open(path) as image:
        image.load()
        if image.mode != 'P':
            raise ValueError('indexed comparison requires a P-mode image')
        raw_palette = image.getpalette('RGB')
        if not raw_palette:
            raise ValueError('image has no palette')
        transparency = image.info.get('transparency')
        if isinstance(transparency, bytes):
            zeros = [i for i,a in enumerate(transparency) if a == 0]
            if len(zeros) > 1 or any(a not in (0,255) for a in transparency):
                raise ValueError('multiple/partial alpha requires an explicit project adapter')
            transparency = zeros[0] if zeros else None
        palette = tuple((raw_palette[i], raw_palette[i+1], raw_palette[i+2]) for i in range(0,len(raw_palette),3))
        return Frame(image.width,image.height,image.tobytes(),palette,transparency).validate()

def prepare_output(directory: Path, previews: bool) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    previous = directory / 'comparison.json'
    if not previews and previous.is_file() and json.loads(previous.read_text(encoding='utf-8')).get('run_options', {}).get('previews'):
        for name in ('before.png', 'after.png'):
            (directory / name).unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('before',type=Path); p.add_argument('after',type=Path)
    p.add_argument('--out-dir',type=Path,required=True)
    p.add_argument('--previews', action=argparse.BooleanOptionalAction, default=True)
    p.add_argument('--png-compress-level', type=int, choices=range(10), default=6)
    a = configured_args(p, "rebuild-pc98-images", "indexed_compare.py")
    try:
        out_resolved = a.out_dir.resolve()
        protected = {a.before.resolve(), a.after.resolve()}
        if out_resolved in protected or any(x.is_relative_to(out_resolved) for x in protected):
            raise ValueError('out_dir must not overwrite input images')
        before,after = load_frame(a.before),load_frame(a.after)
        report = compare_frames(before,after)
        report['inputs'] = [{'path':str(x.resolve()),'sha256':hashlib.sha256(x.read_bytes()).hexdigest()} for x in (a.before,a.after)]
        prepare_output(a.out_dir, a.previews)
        from PIL import Image
        if a.previews:
            for name,frame in [('before',before),('after',after)]:
                preview = Image.new('RGBA',(frame.width,frame.height)); preview.putdata(frame.rgba()); preview.save(a.out_dir/(name+'.png'), compress_level=a.png_compress_level)
        report['run_options']={'previews':a.previews,'png_compress_level':a.png_compress_level}
        (a.out_dir/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False))
        return 0 if report['identical'] else 2
    except CLI_ERRORS as e:
        p.error(str(e))
if __name__ == '__main__':
    raise SystemExit(main())
