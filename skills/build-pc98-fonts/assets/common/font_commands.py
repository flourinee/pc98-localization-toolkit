# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

import argparse
import json
from pathlib import Path


from common.pc98_font import (  # noqa: E402
    Bmp1Image,
    FontMap,
    FontToolError,
    build_font_map,
    decode_text,
    encode_text,
    iter_font_slots,
    load_font_map,
    load_layout,
    sjis_to_jis,
    slot_for_jis,
    verify_bmp,
    write_json,
)


from .collector import (CharacterCollector, _target_fields, collect_csv, collect_json,
                       load_required_chars, parse_targets)
from .glyph_render import render_glyph_mask

def command_collect(args: argparse.Namespace) -> int:
    collector = CharacterCollector(args.encoding, args.selection)
    fields = _target_fields(args)
    inputs: list[str] = []
    csv_paths = [Path(name) for name in args.csv]
    for root_name in args.csv_root:
        root = Path(root_name)
        if not root.is_dir():
            raise FontToolError(f"CSV root is not a directory: {root}")
        csv_paths.extend(sorted(root.rglob("*.csv"), key=lambda item: str(item).lower()))
    visited: set[Path] = set()
    for path in csv_paths:
        key = path.resolve()
        if key in visited:
            continue
        visited.add(key)
        collect_csv(path, collector, fields)
        inputs.append(f"csv:{path}")
    for name in args.json:
        path = Path(name)
        collect_json(path, collector, fields, all_strings=args.all_json_strings)
        inputs.append(f"json:{path}")
    for name in args.text:
        path = Path(name)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise FontToolError(f"cannot read text {path}: {exc}") from exc
        collector.add(text, f"{path.name}:text")
        inputs.append(f"text:{path}")
    for index, literal in enumerate(args.literal, start=1):
        collector.add(literal, f"literal:{index}")
        inputs.append(f"literal:{index}")
    if not inputs:
        raise FontToolError("collect requires at least one CSV, JSON, text, or literal input")
    data = collector.data(inputs)
    write_json(args.out, data)
    summary = data["summary"]
    print(
        f"collected {summary['characters']} characters "
        f"({summary['cjk']} CJK, {summary['other']} other) -> {args.out}"
    )
    return 0


def command_build_map(args: argparse.Namespace) -> int:
    characters, targets = load_required_chars(args.chars)
    for ch, code in parse_targets(args.target).items():
        if ch in targets and targets[ch].upper() != code:
            raise FontToolError(f"conflicting file and command-line target for {ch!r}")
        targets[ch] = code
    unknown = set(targets) - set(characters)
    if unknown:
        raise FontToolError("targets are not in required characters: " + " ".join(sorted(unknown)))
    existing = load_font_map(args.existing) if args.existing else None
    layout = existing.layout if existing is not None and args.profile is None else load_layout(args.profile)
    donor_policy = existing.donor_policy if existing is not None and args.donor_policy is None else (
        args.donor_policy or "assigned-cjk"
    )
    font_map, added = build_font_map(
        characters,
        layout,
        existing=existing,
        donor_policy=donor_policy,
        explicit_targets=targets,
        reserved_codes=args.reserve,
    )
    data = font_map.to_data()
    write_json(args.out, data)
    capacity = len(font_map) + data["allocation"]["available_slots"]
    print(
        f"wrote {len(font_map)} mappings; retained={len(font_map) - len(added)}, "
        f"added={len(added)}, capacity={capacity} -> {args.out}"
    )
    return 0


def _read_text_argument(args: argparse.Namespace) -> str:
    if args.text_value is not None:
        return args.text_value
    try:
        return Path(args.input).read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise FontToolError(f"cannot read text input {args.input}: {exc}") from exc


def command_encode(args: argparse.Namespace) -> int:
    font_map = load_font_map(args.map)
    encoded = encode_text(
        _read_text_argument(args),
        font_map,
        fallback_encoding=args.encoding,
        mapping_policy=args.mapping_policy,
    )
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_bytes(encoded)
        print(f"wrote {len(encoded)} bytes -> {args.out}")
    else:
        print(encoded.hex().upper())
    return 0


def command_decode(args: argparse.Namespace) -> int:
    font_map = load_font_map(args.map)
    if args.hex_value is not None:
        try:
            data = bytes.fromhex(args.hex_value)
        except ValueError as exc:
            raise FontToolError("--hex must contain hexadecimal bytes") from exc
    else:
        try:
            data = Path(args.input).read_bytes()
        except OSError as exc:
            raise FontToolError(f"cannot read binary input {args.input}: {exc}") from exc
    text = decode_text(data, font_map, fallback_encoding=args.encoding, errors=args.errors)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {len(text)} characters -> {args.out}")
    else:
        print(text)
    return 0


def command_render(args: argparse.Namespace) -> int:
    if not 0 <= args.threshold <= 255:
        raise FontToolError("threshold must be in 0..255")
    if args.font_size < 1 or args.scale < 1:
        raise FontToolError("font size and scale must be positive")
    try:
        from PIL import ImageFont
    except ImportError as exc:
        raise FontToolError("render requires Pillow (python -m pip install Pillow)") from exc
    font_map = load_font_map(args.map)
    layout = font_map.layout
    bitmap = Bmp1Image.load(args.template)
    bitmap.require_layout(layout)
    try:
        font = ImageFont.truetype(args.font, args.font_size * args.scale, index=args.font_index)
    except OSError as exc:
        raise FontToolError(f"cannot load font {args.font}: {exc}") from exc
    if args.clear_unused:
        used = set(font_map.bytes_to_char)
        for slot in iter_font_slots(layout, font_map.donor_policy):
            if slot.code not in used:
                bitmap.clear(slot.glyph_x, slot.glyph_y, layout.glyph_width, layout.glyph_height)
    for entry in font_map.entries:
        ch = entry["char"]
        mask = render_glyph_mask(
            ch,
            font,
            layout.glyph_width,
            layout.glyph_height,
            font_size=args.font_size,
            scale=args.scale,
            threshold=args.threshold,
            mode=args.render_mode,
            x_offset=args.x_offset,
            y_offset=args.y_offset,
        )
        x = entry["glyph_x"]
        y = entry["glyph_y"]
        bitmap.clear(x, y, layout.glyph_width, layout.glyph_height)
        bitmap.blit_mask(x, y, mask)
    if Path(args.out).resolve() in {Path(p).resolve() for p in (args.template, args.map, args.font)}:
        raise FontToolError("output cannot overwrite template, map, or source font")
    bitmap.write(args.out)
    print(f"rendered {len(font_map)} glyphs -> {args.out}")
    return 0


def command_verify(args: argparse.Namespace) -> int:
    font_map = load_font_map(args.map)
    report: dict[str, object] = {
        "ok": True,
        "map": args.map,
        "layout": font_map.layout.to_data(),
        "mapped_characters": len(font_map),
        "map_unique": True,
    }
    if args.chars:
        required, _targets = load_required_chars(args.chars)
        missing = [ch for ch in required if ch not in font_map]
        report["required_characters"] = len(required)
        report["missing_characters"] = missing
        if missing:
            report["ok"] = False
    if args.bmp:
        rendered = Bmp1Image.load(args.bmp)
        template = Bmp1Image.load(args.template) if args.template else None
        bmp_report = verify_bmp(font_map, rendered, template)
        report["bitmap"] = bmp_report
        if not bmp_report["ok"]:
            report["ok"] = False
        if args.source_font:
            try:
                from PIL import ImageFont
            except ImportError as exc:
                raise FontToolError(
                    "source-mask verification requires Pillow (python -m pip install Pillow)"
                ) from exc
            try:
                font = ImageFont.truetype(
                    args.source_font,
                    args.source_font_size,
                    index=args.source_font_index,
                )
            except OSError as exc:
                raise FontToolError(f"cannot load source font {args.source_font}: {exc}") from exc
            mismatched: list[str] = []
            mismatched_pixels = 0
            layout = font_map.layout
            for entry in font_map.entries:
                ch = entry["char"]
                expected = render_glyph_mask(
                    ch,
                    font,
                    layout.glyph_width,
                    layout.glyph_height,
                    font_size=args.source_font_size,
                    scale=1,
                    threshold=0,
                    mode="native-mask",
                    x_offset=args.source_x_offset,
                    y_offset=args.source_y_offset,
                )
                glyph_x = entry["glyph_x"]
                glyph_y = entry["glyph_y"]
                difference = sum(
                    (rendered.get_bit(glyph_x + x, glyph_y + y) == rendered.black_bit)
                    != expected[y][x]
                    for y in range(layout.glyph_height)
                    for x in range(layout.glyph_width)
                )
                if difference:
                    mismatched.append(ch)
                    mismatched_pixels += difference
            source_report = {
                "ok": not mismatched,
                "font": args.source_font,
                "font_size": args.source_font_size,
                "font_index": args.source_font_index,
                "checked_glyphs": len(font_map),
                "mismatched_glyphs": mismatched,
                "mismatched_pixels": mismatched_pixels,
                "copy_mode": "strict-binary-native-mask",
            }
            report["source_masks"] = source_report
            if mismatched:
                report["ok"] = False
    elif args.source_font:
        raise FontToolError("--source-font requires --bmp")
    elif args.template:
        raise FontToolError("--template requires --bmp")
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def command_inspect(args: argparse.Namespace) -> int:
    font_map: FontMap | None = load_font_map(args.map) if args.map else None
    layout = font_map.layout if font_map is not None else load_layout(args.profile)
    owner: str | None = None
    if args.char:
        if font_map is None:
            raise FontToolError("inspect --char requires --map")
        code = font_map.char_to_bytes.get(args.char)
        if code is None:
            raise FontToolError(f"character is not mapped: {args.char!r}")
        owner = args.char
    else:
        try:
            code = bytes.fromhex(args.sjis)
        except ValueError as exc:
            raise FontToolError("--sjis must contain hexadecimal bytes") from exc
        if len(code) != 2:
            raise FontToolError("--sjis must contain exactly two bytes")
        if font_map is not None:
            owner = font_map.bytes_to_char.get(code)
    jis1, jis2 = sjis_to_jis(code[0], code[1])
    slot = slot_for_jis(layout, jis1, jis2)
    print(
        json.dumps(
            {
                "sjis": code.hex().upper(),
                "jis": f"{jis1:02X}{jis2:02X}",
                "original": slot.original,
                "owner": owner,
                "cell": [slot.cell_x, slot.cell_y],
                "glyph": [slot.glyph_x, slot.glyph_y],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0
