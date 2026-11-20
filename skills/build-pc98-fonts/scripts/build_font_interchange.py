#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build reproducible multi-source neutral glyphs with exact per-glyph provenance."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from font_sources import load_profile, profile_inputs, sha, wqy_profile
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets'))
from common.pc98_font import load_font_map, FontToolError
from common.fontmap_tool import render_glyph_mask
from build_wqy_interchange import pack_rows

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args
from pc98_toolkit.io import CLI_ERRORS


def build(profile_path, map_path, out_dir, defaults=None, columns=32):
    from PIL import Image, ImageFont
    from fontTools.ttLib import TTFont
    profile_path, map_path, out_dir = map(Path, (profile_path, map_path, out_dir))
    out_resolved = out_dir.resolve()
    protected = {profile_path.resolve(), map_path.resolve()}
    if out_resolved in protected or any(p.is_relative_to(out_resolved) for p in protected):
        raise ValueError('out_dir must not overwrite input files')
    if columns < 1:
        raise ValueError('columns must be a positive integer')
    profile = load_profile(profile_path)
    if any(path.is_relative_to(out_resolved) for path in profile_inputs(profile, profile_path.parent)):
        raise ValueError('out_dir must stay separate from source fonts and provenance files')
    allowed = {'font_index', 'threshold', 'render_mode', 'x_offset', 'y_offset'}
    fallback = {k: v for k, v in (defaults or {}).items() if k in allowed}
    profile['sources'] = [{**fallback, **source} for source in profile['sources']]
    mapping = load_font_map(map_path)
    layout = mapping.layout
    if not mapping.entries:
        raise ValueError('empty font map')
    sources = {s['id']: s for s in profile['sources']}
    loaded = {}
    for identifier, source in sources.items():
        path = profile_path.parent / source['path']
        index = source.get('font_index', 0)
        if index < 0:
            raise ValueError('font_index must be nonnegative')
        with TTFont(path, fontNumber=index, lazy=True) as font:
            cmap = font.getBestCmap() or {}
        loaded[identifier] = (ImageFont.truetype(str(path), source['font_size'], index=index), cmap)
    used_chars = {str(e['char']) for e in mapping.entries}
    if set(profile.get('glyph_sources', {})) - used_chars:
        raise ValueError('source overrides reference characters outside this map')
    payload = bytearray()
    entries = []
    masks = []
    for entry in mapping.entries:
        char = str(entry['char'])
        identifier = profile.get('glyph_sources', {}).get(char, profile['default_source'])
        source = sources[identifier]
        font, cmap = loaded[identifier]
        if ord(char) not in cmap or cmap[ord(char)] == '.notdef':
            raise ValueError(f'missing glyph U+{ord(char):04X} in {identifier}')
        rows = render_glyph_mask(
            char,
            font,
            layout.glyph_width,
            layout.glyph_height,
            font_size=source['font_size'],
            scale=1,
            threshold=source.get('threshold', 128),
            mode=source.get('render_mode', 'native-mask'),
            x_offset=source.get('x_offset', 0),
            y_offset=source.get('y_offset', 0),
        )
        binary = pack_rows(rows)
        mask, bearing = font.getmask2(char, mode='L', anchor='la')
        entries.append({
            'char': char,
            'code': entry.get('code', entry.get('sjis_hex')),
            'offset': len(payload),
            'length': len(binary),
            'sha256': hashlib.sha256(binary).hexdigest(),
            'source_id': identifier,
            'source_sha256': source['sha256'],
            'font_size': source['font_size'],
            'font_index': source.get('font_index', 0),
            'license': source['license'],
            'source_bearing': list(bearing),
            'source_mask_size': list(mask.size),
            'advance': float(font.getlength(char)),
            'render_mode': source.get('render_mode', 'native-mask'),
            'x_offset': source.get('x_offset', 0),
            'y_offset': source.get('y_offset', 0),
        })
        payload.extend(binary)
        masks.append(rows)
    columns = min(columns, len(masks))
    atlas = Image.new('1', (columns * layout.glyph_width, ((len(masks) + columns - 1) // columns) * layout.glyph_height), 1)
    for i, rows in enumerate(masks):
        for y, row in enumerate(rows):
            for x, ink in enumerate(row):
                if ink:
                    atlas.putpixel(((i % columns) * layout.glyph_width + x, (i // columns) * layout.glyph_height + y), 0)
    report = {
        'format': 'pc98-glyph-interchange-v2',
        'map_sha256': sha(map_path),
        'profile_sha256': sha(profile_path),
        'width': layout.glyph_width,
        'height': layout.glyph_height,
        'stride': (layout.glyph_width + 7) // 8,
        'ordering': 'row-major-msb-first-1-is-ink',
        'interchange_sha256': hashlib.sha256(payload).hexdigest(),
        'entries': entries,
        'sources': profile['sources'],
        'build_options': {'columns': columns, 'source_defaults': fallback},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'glyphs.bin').write_bytes(payload)
    atlas.save(out_dir / 'atlas.png')
    (out_dir / 'glyphs.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    q = sub.add_parser('wqy-profile')
    q.add_argument('--out', type=Path, required=True)
    q = sub.add_parser('build')
    q.add_argument('--profile', type=Path, required=True)
    q.add_argument('--map', type=Path, required=True)
    q.add_argument('--out-dir', type=Path, required=True)
    q.add_argument('--columns', type=int, default=32)
    a = configured_args(p, "build-pc98-fonts", "build_font_interchange.py")
    try:
        if a.command == 'wqy-profile':
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(json.dumps(wqy_profile(Path(__file__).resolve().parents[1]), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        else:
            report = build(a.profile, a.map, a.out_dir, a.pc98_options, a.columns)
            print(f"built {len(report['entries'])} source-attributed glyphs")
        return 0
    except (FontToolError, *CLI_ERRORS) as e:
        p.error(str(e))


if __name__ == '__main__':
    raise SystemExit(main())
