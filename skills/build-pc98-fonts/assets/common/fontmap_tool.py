#!/usr/bin/env python3
"""Generic character-map and 1-bpp bitmap-font tool for PC-98 localization."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Iterable, Mapping, Sequence, TypedDict, cast

if TYPE_CHECKING:
    from PIL.ImageFont import FreeTypeFont

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.pc98_font import (  # noqa: E402
    REQUIRED_CHARS_FORMAT,
    Bmp1Image,
    FontMap,
    FontToolError,
    MappingError,
    build_font_map,
    decode_text,
    encode_text,
    is_cjk,
    iter_font_slots,
    load_font_map,
    load_layout,
    requires_mapping,
    sjis_to_jis,
    slot_for_jis,
    verify_bmp,
    write_json,
)


DEFAULT_TARGET_FIELDS = (
    "translation",
    "target",
    "translated_text",
    "text_zh",
    "zh_cn",
    "zh-CN",
    "zh",
)
DEFAULT_SOURCE_FIELDS = {"source", "source_text", "original"}


class RequiredCharacters(TypedDict):
    format: str
    encoding: str
    selection_policy: str
    characters: list[str]
    sources: dict[str, list[str]]
    summary: dict[str, int]
    inputs: list[str]


class CharacterCollector:
    def __init__(self, encoding: str, policy: str) -> None:
        self.encoding = encoding
        self.policy = policy
        self.characters: list[str] = []
        self.sources: dict[str, list[str]] = {}

    def add(self, text: str, source: str) -> None:
        for ch in text:
            if not requires_mapping(ch, self.encoding, self.policy):
                continue
            if ch not in self.sources:
                self.characters.append(ch)
                self.sources[ch] = []
            if source not in self.sources[ch]:
                self.sources[ch].append(source)

    def data(self, inputs: Sequence[str]) -> RequiredCharacters:
        return {
            "format": REQUIRED_CHARS_FORMAT,
            "encoding": self.encoding,
            "selection_policy": self.policy,
            "characters": self.characters,
            "sources": self.sources,
            "summary": {
                "characters": len(self.characters),
                "cjk": sum(is_cjk(ch) for ch in self.characters),
                "other": sum(not is_cjk(ch) for ch in self.characters),
            },
            "inputs": list(inputs),
        }


def _target_fields(args: argparse.Namespace) -> tuple[str, ...]:
    return tuple(args.field) if args.field else DEFAULT_TARGET_FIELDS


def collect_csv(path: Path, collector: CharacterCollector, fields: Sequence[str]) -> None:
    try:
        handle = path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise FontToolError(f"cannot read CSV {path}: {exc}") from exc
    with handle:
        reader = csv.DictReader(handle)
        header = list(reader.fieldnames or [])
        selected = [field for field in fields if field in header]
        if not selected:
            raise FontToolError(
                f"CSV {path} has none of the requested target fields: {', '.join(fields)}"
            )
        for row_number, row in enumerate(reader, start=2):
            identity = row.get("id") or row.get("index") or f"row{row_number}"
            for field in selected:
                value = row.get(field, "") or ""
                if value:
                    collector.add(value, f"{path.name}:{identity}:{field}")


def _collect_json_value(
    value: object,
    collector: CharacterCollector,
    source: str,
    fields: set[str],
    path: str = "$",
    *,
    all_strings: bool = False,
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if key in DEFAULT_SOURCE_FIELDS:
                continue
            if isinstance(child, str) and (all_strings or key in fields):
                collector.add(child, f"{source}:{child_path}")
            else:
                _collect_json_value(
                    child,
                    collector,
                    source,
                    fields,
                    child_path,
                    all_strings=all_strings,
                )
    elif isinstance(value, list):
        for index, child in enumerate(value):
            child_path = f"{path}[{index}]"
            if all_strings and isinstance(child, str):
                collector.add(child, f"{source}:{child_path}")
            else:
                _collect_json_value(
                    child,
                    collector,
                    source,
                    fields,
                    child_path,
                    all_strings=all_strings,
                )


def collect_json(
    path: Path,
    collector: CharacterCollector,
    fields: Sequence[str],
    *,
    all_strings: bool,
) -> None:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise FontToolError(f"cannot read JSON {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise FontToolError(f"invalid JSON in {path}: {exc}") from exc
    _collect_json_value(value, collector, path.name, set(fields), all_strings=all_strings)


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


def load_required_chars(path: str | Path) -> tuple[list[str], dict[str, str]]:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise FontToolError(f"cannot read required characters {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise FontToolError(f"invalid JSON in required characters {path}: {exc}") from exc
    if not isinstance(data, Mapping) or not isinstance(data.get("characters"), list):
        raise FontToolError("required-character JSON must contain a characters list")
    characters: list[str] = []
    seen: set[str] = set()
    for index, ch in enumerate(data["characters"]):
        if not isinstance(ch, str) or len(ch) != 1:
            raise FontToolError(f"required character {index} is not one scalar")
        if ch in seen:
            continue
        seen.add(ch)
        characters.append(ch)
    targets: dict[str, str] = {}
    raw_targets = data.get("targets", {})
    if raw_targets is not None:
        if not isinstance(raw_targets, Mapping):
            raise FontToolError("required-character targets must be an object")
        for ch, code in raw_targets.items():
            if not isinstance(ch, str) or len(ch) != 1 or not isinstance(code, str):
                raise FontToolError("targets must be one-character keys and hexadecimal strings")
            targets[ch] = code
    return characters, targets


def parse_targets(values: Iterable[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            raise FontToolError(f"target must be CHAR=SJISHEX: {value!r}")
        ch, code = value.split("=", 1)
        if len(ch) != 1:
            raise FontToolError(f"target key must be one character: {ch!r}")
        code = code.strip().upper()
        previous = result.get(ch)
        if previous is not None and previous != code:
            raise FontToolError(f"conflicting explicit targets for {ch!r}")
        result[ch] = code
    return result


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
    write_json(args.out, font_map.to_data())
    capacity = len(font_map) + int(font_map.to_data()["allocation"]["available_slots"])
    print(
        f"wrote {len(font_map)} mappings; retained={len(font_map) - len(added)}, "
        f"added={len(added)}, capacity={capacity} -> {args.out}"
    )
    return 0


def _read_text_argument(args: argparse.Namespace) -> str:
    if args.text_value is not None:
        return args.text_value
    try:
        return Path(args.input).read_text(encoding="utf-8-sig")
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


def render_glyph_mask(
    ch: str,
    font: FreeTypeFont,
    width: int,
    height: int,
    *,
    font_size: int,
    scale: int,
    threshold: int,
    mode: str,
    x_offset: int,
    y_offset: int,
) -> list[list[bool]]:
    try:
        from PIL import Image, ImageChops, ImageDraw
    except ImportError as exc:
        raise FontToolError("render requires Pillow (python -m pip install Pillow)") from exc
    if mode == "native-mask":
        if scale != 1:
            raise FontToolError("native-mask render mode requires --scale 1")
        # The caller supplies the FreeType font loaded by the source adapter.
        mask, offset = font.getmask2(ch, mode="L", anchor="la")
        mask_bytes = bytes(mask)
        values = set(mask_bytes)
        if not values or not values.issubset({0, 255}) or 255 not in values:
            raise FontToolError(
                f"source is not a non-empty strict binary strike for {ch} U+{ord(ch):04X}: "
                f"values={sorted(values)[:12]}"
            )
        advance = float(font.getlength(ch))
        advance_pixels = round(advance)
        if abs(advance - advance_pixels) > 1e-6 or not 1 <= advance_pixels <= width:
            raise FontToolError(
                f"native advance does not fit the {width}-pixel cell for "
                f"{ch} U+{ord(ch):04X}: {advance}"
            )
        # Preserve the source bearing. Only a genuinely narrow source strike
        # is positioned in the middle of the destination cell, exactly as in
        # the supplied WQY15 component builder.
        cell_x = (width - advance_pixels) // 2
        left = int(offset[0]) + cell_x + x_offset
        top = int(offset[1]) + y_offset
        if left < 0 or top < 0 or left + mask.size[0] > width or top + mask.size[1] > height:
            raise FontToolError(
                f"native mask does not fit {width}x{height} for {ch} U+{ord(ch):04X}: "
                f"size={mask.size}, offset={offset}, cell_x={cell_x}, "
                f"user_offset=({x_offset},{y_offset})"
            )
        rows = [[False for _x in range(width)] for _y in range(height)]
        for yy in range(mask.size[1]):
            for xx in range(mask.size[0]):
                if mask_bytes[yy * mask.size[0] + xx] == 255:
                    rows[top + yy][left + xx] = True
        return rows

    canvas_size = max(64, font_size * scale * 4, width * scale * 3, height * scale * 3)
    image = Image.new("L", (canvas_size, canvas_size), 255)
    draw = ImageDraw.Draw(image)
    bounds = draw.textbbox((0, 0), ch, font=font)
    if bounds is None:
        raise FontToolError(f"font returned no glyph for {ch} U+{ord(ch):04X}")
    padding = max(4, scale * 2)
    draw.text((padding - bounds[0], padding - bounds[1]), ch, font=font, fill=0)
    ink_bounds = ImageChops.invert(image).getbbox()
    if ink_bounds is None:
        raise FontToolError(f"rendered glyph is empty: {ch} U+{ord(ch):04X}")
    ink = image.crop(ink_bounds)
    if mode == "fit":
        ratio = min(width / ink.width, height / ink.height)
        target_width = max(1, min(width, round(ink.width * ratio)))
        target_height = max(1, min(height, round(ink.height * ratio)))
        ink = ink.resize((target_width, target_height), Image.Resampling.LANCZOS)
    elif mode == "native":
        if scale != 1:
            raise FontToolError("native render mode requires --scale 1")
        if ink.width > width or ink.height > height:
            raise FontToolError(
                f"native glyph {ch!r} is {ink.width}x{ink.height}, larger than {width}x{height}"
            )
    else:
        raise FontToolError(f"unknown render mode: {mode}")
    left = (width - ink.width) // 2 + x_offset
    top = (height - ink.height) // 2 + y_offset
    if left < 0 or top < 0 or left + ink.width > width or top + ink.height > height:
        raise FontToolError(f"render offsets clip glyph {ch!r}")
    target = Image.new("L", (width, height), 255)
    target.paste(ink, (left, top))
    rows = [
        [cast(int, target.getpixel((x, y))) < threshold for x in range(width)]
        for y in range(height)
    ]
    if not any(any(row) for row in rows):
        raise FontToolError(f"threshold produced an empty glyph: {ch!r}")
    return rows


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
        ch = str(entry["char"])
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
        x = int(entry["glyph_x"])
        y = int(entry["glyph_y"])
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
                ch = str(entry["char"])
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
                glyph_x = int(entry["glyph_x"])
                glyph_y = int(entry["glyph_y"])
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    collect = subparsers.add_parser("collect", help="collect characters from translated assets")
    collect.add_argument("--csv", action="append", default=[], help="translation CSV; repeatable")
    collect.add_argument("--csv-root", action="append", default=[], help="recursive CSV directory")
    collect.add_argument("--json", action="append", default=[], help="translation JSON; repeatable")
    collect.add_argument("--text", action="append", default=[], help="plain UTF-8 text; repeatable")
    collect.add_argument("--literal", action="append", default=[], help="literal final text")
    collect.add_argument("--field", action="append", default=[], help="target field; repeatable")
    collect.add_argument("--all-json-strings", action=argparse.BooleanOptionalAction, help="collect every JSON string except source fields")
    collect.add_argument("--encoding", default="shift_jis", help="native fallback codec")
    collect.add_argument(
        "--selection",
        choices=("cjk", "unencodable", "non-ascii", "all"),
        default="cjk",
        help="which characters require custom slots",
    )
    collect.add_argument("--out", required=True)
    collect.set_defaults(func=command_collect)

    build = subparsers.add_parser("build-map", help="create or stably extend a character map")
    build.add_argument("--chars", required=True, help="required-character JSON from collect")
    build.add_argument("--existing", help="existing map from the same game/project")
    build.add_argument("--profile", help="explicit recovered game layout profile JSON; required without --existing")
    build.add_argument("--donor-policy", choices=("assigned-cjk", "assigned", "all"))
    build.add_argument("--target", action="append", default=[], help="explicit CHAR=SJISHEX assignment")
    build.add_argument(
        "--reserve",
        action="append",
        default=[],
        help="SJISHEX donor code that must retain its native glyph; repeatable",
    )
    build.add_argument("--out", required=True)
    build.set_defaults(func=command_build_map)

    encode = subparsers.add_parser("encode", help="encode Unicode text through a map")
    encode.add_argument("--map", required=True)
    source = encode.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", dest="text_value")
    source.add_argument("--input")
    encode.add_argument("--encoding", help="override the map fallback codec")
    encode.add_argument(
        "--mapping-policy",
        choices=("cjk", "unencodable", "non-ascii", "all"),
        default="cjk",
    )
    encode.add_argument("--out", help="binary output; otherwise print hexadecimal")
    encode.set_defaults(func=command_encode)

    decode = subparsers.add_parser("decode", help="decode mapped/native bytes to Unicode")
    decode.add_argument("--map", required=True)
    source = decode.add_mutually_exclusive_group(required=True)
    source.add_argument("--hex", dest="hex_value")
    source.add_argument("--input")
    decode.add_argument("--encoding", help="override the map fallback codec")
    decode.add_argument("--errors", choices=("strict", "replace"), default="strict")
    decode.add_argument("--out", help="UTF-8 output; otherwise print text")
    decode.set_defaults(func=command_decode)

    render = subparsers.add_parser("render", help="render mapped glyphs into a 1-bpp BMP")
    render.add_argument("--template", required=True, help="uncompressed 1-bpp base BMP")
    render.add_argument("--map", required=True)
    render.add_argument("--font", required=True, help="TTF/OTF/TTC source font")
    render.add_argument("--font-index", type=int, default=0)
    render.add_argument("--font-size", type=int, default=16)
    render.add_argument("--scale", type=int, default=4)
    render.add_argument(
        "--render-mode",
        choices=("fit", "native", "native-mask"),
        default="fit",
        help="native-mask copies a strict 0/255 strike without scaling, trimming, or thresholding",
    )
    render.add_argument("--threshold", type=int, default=160)
    render.add_argument("--x-offset", type=int, default=0)
    render.add_argument("--y-offset", type=int, default=0)
    render.add_argument("--clear-unused", action=argparse.BooleanOptionalAction, help="blank all unused donor cells")
    render.add_argument("--out", required=True)
    render.set_defaults(func=command_render)

    verify = subparsers.add_parser("verify", help="verify map coverage and rendered bitmap")
    verify.add_argument("--map", required=True)
    verify.add_argument("--chars")
    verify.add_argument("--bmp")
    verify.add_argument("--template")
    verify.add_argument("--source-font", help="require every BMP glyph to equal this native strike")
    verify.add_argument("--source-font-size", type=int, default=18)
    verify.add_argument("--source-font-index", type=int, default=0)
    verify.add_argument("--source-x-offset", type=int, default=0)
    verify.add_argument("--source-y-offset", type=int, default=0)
    verify.add_argument("--report")
    verify.set_defaults(func=command_verify)

    inspect = subparsers.add_parser("inspect", help="show code, JIS, cell, and glyph coordinates")
    inspect.add_argument("--map")
    inspect.add_argument("--profile", help="layout profile JSON")
    source = inspect.add_mutually_exclusive_group(required=True)
    source.add_argument("--sjis")
    source.add_argument("--char")
    inspect.set_defaults(func=command_inspect)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "pc98-runtime"))
    from pc98_options import configured_args
    args = configured_args(build_parser(), "build-pc98-fonts", "fontmap_tool.py", argv)
    try:
        return args.func(args)
    except (FontToolError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
