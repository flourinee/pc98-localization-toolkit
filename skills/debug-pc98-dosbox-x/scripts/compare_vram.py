#!/usr/bin/env python3
"""Compare a verified 640x400 four-plane PC-98 graphics-page capture."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "rebuild-pc98-images" / "scripts"))
from indexed_compare import Frame, compare_frames, pixel_difference

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args

WIDTH, HEIGHT, STRIDE, PLANE_BYTES = 640, 400, 80, 0x8000


def decode(raw):
    if len(raw) != 4 * PLANE_BYTES:
        raise ValueError('Expected exactly four concatenated 0x8000-byte planes')
    return bytes(sum(((raw[p * PLANE_BYTES + y * STRIDE + x // 8] >> (7 - x % 8)) & 1) << p
                     for p in range(4)) for y in range(HEIGHT) for x in range(WIDTH))


def palette_rgb(raw, fmt):
    if len(raw) != 48:
        raise ValueError('Expected exactly 48 palette bytes')
    if fmt == 'brg4-planar':
        if max(raw) > 15:
            raise ValueError('brg4-planar requires 4-bit channels in B[16], R[16], G[16] order')
        return bytes(raw[i + offset] * 17 for i in range(16) for offset in [16, 32, 0])
    if fmt == 'rgb8-interleaved':
        return raw
    raise ValueError('Unsupported palette format')


def png(pixels, palette, compress_level=9):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    rows = b''.join(b'\0' + pixels[y * WIDTH:(y + 1) * WIDTH] for y in range(HEIGHT))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', WIDTH, HEIGHT, 8, 3, 0, 0, 0))
            + chunk(b'PLTE', palette) + chunk(b'IDAT', zlib.compress(rows, compress_level)) + chunk(b'IEND', b''))


def difference(left, right):
    return pixel_difference(left, right, WIDTH, HEIGHT)


def compare(before, after, palette_format, out_dir, vram_name='CGVRAM.BIN', palette_name='CGPAL.BIN', previews=True, png_compress_level=9):
    if out_dir.exists():
        raise FileExistsError('Use a fresh comparison directory')
    frames = []
    for folder in [before, after]:
        raw = (folder / vram_name).read_bytes()
        pal = (folder / palette_name).read_bytes()
        pixels = decode(raw)
        rgb = palette_rgb(pal, palette_format)
        frames.append({'raw': raw, 'palette': pal, 'pixels': pixels, 'rgb_palette': rgb})
    a, b = frames
    frames_common = [Frame(WIDTH, HEIGHT, f['pixels'], tuple(tuple(f['rgb_palette'][i:i+3]) for i in range(0,48,3))) for f in frames]
    shared = compare_frames(*frames_common)
    indices = shared['pixel_indices']
    rgb_difference = shared['visible_rgba']
    palette_equal = a['palette'] == b['palette']
    report = {'ok': True, 'identical': indices['count'] == 0 and palette_equal,
              'visible_rgb_identical': rgb_difference['count'] == 0,
              'pixel_indices': indices, 'rgb_pixels': rgb_difference,
              'palette_equal': palette_equal, 'palette_changed_byte_offsets': [i for i in range(48) if a['palette'][i] != b['palette'][i]],
              'raw_vram_equal': a['raw'] == b['raw'], 'palette_format': palette_format,
              'geometry': {'width': WIDTH, 'height': HEIGHT, 'stride': STRIDE, 'plane_bytes': PLANE_BYTES},
              'scope': 'Only the captured graphics page; no text layer, display-page selection, scrolling or natural-route proof.',
              'inputs': [{'folder': str(folder.resolve()), 'vram_sha256': hashlib.sha256(f['raw']).hexdigest(),
                          'palette_sha256': hashlib.sha256(f['palette']).hexdigest(),
                          'pixels_sha256': hashlib.sha256(f['pixels']).hexdigest()}
                         for folder, f in zip([before, after], frames)]}
    out_dir.mkdir(parents=True, exist_ok=False)
    if previews:
        for label, frame in zip(['before', 'after'], frames):
            (out_dir / (label + '.png')).write_bytes(png(frame['pixels'], frame['rgb_palette'], png_compress_level))
    report['run_options']={'previews':previews,'png_compress_level':png_compress_level}
    (out_dir / 'comparison.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    parser.add_argument('--palette-format', choices=['brg4-planar', 'rgb8-interleaved'], required=True)
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--vram-name', default='CGVRAM.BIN')
    parser.add_argument('--palette-name', default='CGPAL.BIN')
    parser.add_argument('--previews', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--png-compress-level', type=int, choices=range(10), default=9)
    args = configured_args(parser, "debug-pc98-dosbox-x", "compare_vram.py")
    try:
        report = compare(args.before, args.after, args.palette_format, args.out_dir, args.vram_name, args.palette_name, args.previews, args.png_compress_level)
    except Exception as error:
        print(json.dumps({'ok': False, 'error': f'{type(error).__name__}: {error}'}, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['identical'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
