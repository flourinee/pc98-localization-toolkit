#!/usr/bin/env python3
"""Reusable PC-98 bitmap-font and custom Shift-JIS mapping primitives.

The module deliberately contains no game-specific file offsets or record
formats.  A :class:`FontLayout` describes the part of a 1-bpp bitmap occupied
by JIS cells; a :class:`FontMap` binds Unicode characters to those cells.
"""

from __future__ import annotations

import codecs
import json
import os
import sys
import tempfile
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Sequence, TypedDict


MAP_FORMAT = "pc98_font_map_v1"
REQUIRED_CHARS_FORMAT = "pc98_required_chars_v1"


class FontToolError(RuntimeError):
    """Base error for font/map operations."""


class MappingError(FontToolError):
    """Raised when text cannot be represented by a font map."""


def sjis_codec(encoding: str) -> str:
    """Resolve a fallback codec with the same lead-byte grammar as the font map."""
    try:
        name = codecs.lookup(encoding).name
    except LookupError as exc:
        raise MappingError(f"unknown fallback encoding: {encoding}") from exc
    if name not in {"shift_jis", "cp932", "shift_jis_2004", "shift_jisx0213", "ascii"}:
        raise MappingError(f"font maps require a Shift-JIS-compatible fallback codec: {encoding}")
    return name


def _integer(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise FontToolError(f"layout field {field!r} must be an integer")
    return value


@dataclass(frozen=True)
class FontLayout:
    """Coordinates and encoding rules for a rectangular PC-98 font atlas."""

    name: str
    image_width: int
    image_height: int
    cell_width: int
    cell_height: int
    glyph_width: int
    glyph_height: int
    origin_x: int
    origin_y: int
    glyph_offset_x: int
    glyph_offset_y: int
    jis1_start: int
    jis1_end: int
    jis2_start: int
    jis2_end: int
    fallback_encoding: str

    def __post_init__(self) -> None:
        positive = (
            "image_width",
            "image_height",
            "cell_width",
            "cell_height",
            "glyph_width",
            "glyph_height",
        )
        for field in positive:
            if getattr(self, field) <= 0:
                raise FontToolError(f"layout {field} must be positive")
        if not (0x21 <= self.jis1_start <= self.jis1_end <= 0x7E):
            raise FontToolError("layout jis1 range must be inside 0x21..0x7E")
        if not (0x21 <= self.jis2_start <= self.jis2_end <= 0x7E):
            raise FontToolError("layout jis2 range must be inside 0x21..0x7E")
        if self.glyph_offset_x < 0 or self.glyph_offset_y < 0:
            raise FontToolError("glyph offsets cannot be negative")
        if self.glyph_offset_x + self.glyph_width > self.cell_width:
            raise FontToolError("glyph width and x offset exceed the cell")
        if self.glyph_offset_y + self.glyph_height > self.cell_height:
            raise FontToolError("glyph height and y offset exceed the cell")
        right = self.origin_x + self.columns * self.cell_width
        bottom = self.origin_y + self.rows * self.cell_height
        if self.origin_x < 0 or self.origin_y < 0:
            raise FontToolError("font origin cannot be negative")
        if right > self.image_width or bottom > self.image_height:
            raise FontToolError("managed font rectangle exceeds the image")
        sjis_codec(self.fallback_encoding)

    @property
    def columns(self) -> int:
        return self.jis1_end - self.jis1_start + 1

    @property
    def rows(self) -> int:
        return self.jis2_end - self.jis2_start + 1

    @property
    def physical_capacity(self) -> int:
        return self.columns * self.rows

    def cell_coords(self, jis1: int, jis2: int) -> tuple[int, int]:
        if not self.contains_jis(jis1, jis2):
            raise FontToolError(f"JIS cell {jis1:02X}{jis2:02X} is outside layout {self.name}")
        return (
            self.origin_x + (jis1 - self.jis1_start) * self.cell_width,
            self.origin_y + (jis2 - self.jis2_start) * self.cell_height,
        )

    def glyph_coords(self, jis1: int, jis2: int) -> tuple[int, int]:
        cell_x, cell_y = self.cell_coords(jis1, jis2)
        return cell_x + self.glyph_offset_x, cell_y + self.glyph_offset_y

    def contains_jis(self, jis1: int, jis2: int) -> bool:
        return (
            self.jis1_start <= jis1 <= self.jis1_end
            and self.jis2_start <= jis2 <= self.jis2_end
        )

    def to_data(self) -> dict[str, object]:
        data = asdict(self)
        data["jis1_range"] = [f"0x{self.jis1_start:02X}", f"0x{self.jis1_end:02X}"]
        data["jis2_range"] = [f"0x{self.jis2_start:02X}", f"0x{self.jis2_end:02X}"]
        data["columns"] = self.columns
        data["rows"] = self.rows
        data["physical_capacity"] = self.physical_capacity
        return data

    @classmethod
    def from_data(cls, value: object) -> "FontLayout":
        if not isinstance(value, Mapping):
            raise FontToolError("layout must be a JSON object")
        aliases = {
            "cell": ("cell_width", "cell_height"),
            "glyph": ("glyph_width", "glyph_height"),
        }
        normalized = dict(value)
        for source, targets in aliases.items():
            if source in normalized:
                for target in targets:
                    normalized.setdefault(target, normalized[source])
        if "jis_byte1_range" in normalized and "jis1_range" not in normalized:
            normalized["jis1_range"] = normalized["jis_byte1_range"]
        if "jis_byte2_range" in normalized and "jis2_range" not in normalized:
            normalized["jis2_range"] = normalized["jis_byte2_range"]

        def parse_range(name: str, first: str, last: str) -> None:
            raw = normalized.get(name)
            if raw is None:
                return
            if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)) or len(raw) != 2:
                raise FontToolError(f"layout {name} must contain two integers")
            parsed: list[int] = []
            for item in raw:
                if isinstance(item, int) and not isinstance(item, bool):
                    parsed.append(item)
                elif isinstance(item, str):
                    try:
                        parsed.append(int(item, 0))
                    except ValueError as exc:
                        raise FontToolError(f"invalid value in layout {name}: {item!r}") from exc
                else:
                    raise FontToolError(f"invalid value in layout {name}: {item!r}")
            normalized.setdefault(first, parsed[0])
            normalized.setdefault(last, parsed[1])

        parse_range("jis1_range", "jis1_start", "jis1_end")
        parse_range("jis2_range", "jis2_start", "jis2_end")
        allowed = set(cls.__dataclass_fields__)
        kwargs: dict[str, object] = {}
        for key in allowed:
            if key not in normalized:
                continue
            if key == "name" or key == "fallback_encoding":
                if not isinstance(normalized[key], str):
                    raise FontToolError(f"layout field {key!r} must be text")
                kwargs[key] = normalized[key]
            else:
                kwargs[key] = _integer(normalized[key], key)
        missing = allowed - set(kwargs)
        if missing:
            raise FontToolError(
                "explicit layout is missing required fields: " + ", ".join(sorted(missing))
            )
        return cls(**kwargs)  # type: ignore[arg-type]


def load_layout(source: str | Path | Mapping[str, object] | FontLayout | None) -> FontLayout:
    """Load an explicit game layout object or JSON profile."""
    if source is None:
        raise FontToolError("an explicit game font layout profile is required")
    if isinstance(source, FontLayout):
        return source
    if isinstance(source, Mapping):
        root = source.get("layout", source)
        return FontLayout.from_data(root)
    path = Path(source)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise FontToolError(f"cannot read layout profile {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise FontToolError(f"invalid JSON layout profile {path}: {exc}") from exc
    return load_layout(data)


def is_cjk(ch: str) -> bool:
    """Return whether a scalar is a CJK ideograph (including extensions)."""
    if len(ch) != 1:
        return False
    value = ord(ch)
    return (
        value == 0x3007
        or 0x3400 <= value <= 0x4DBF
        or 0x4E00 <= value <= 0x9FFF
        or 0xF900 <= value <= 0xFAFF
        or 0x20000 <= value <= 0x2FA1F
        or 0x30000 <= value <= 0x323AF
    )


def validate_scalar(ch: str) -> None:
    if len(ch) != 1:
        raise MappingError("expected one Unicode scalar")
    category = unicodedata.category(ch)
    if (
        ord(ch) < 0x20
        or ord(ch) == 0x7F
        or category in {"Cf", "Cs", "Co"}
        or category.startswith("M")
        or ch == "\uFFFD"
    ):
        raise MappingError(f"unsafe text character U+{ord(ch):04X}")


def requires_mapping(ch: str, encoding: str = "shift_jis", policy: str = "cjk") -> bool:
    """Decide whether a character must use a custom two-byte slot.

    ``cjk`` (default) maps all CJK plus characters unavailable in the fallback
    codec. ``unencodable`` maps only unavailable characters. ``non-ascii``
    maps every non-ASCII character and ``all`` maps every printable scalar.
    """
    if len(ch) != 1:
        raise ValueError("requires_mapping expects one Unicode scalar")
    if policy == "all":
        return ord(ch) >= 0x20 and ord(ch) != 0x7F
    if policy == "non-ascii":
        return ord(ch) > 0x7F
    if policy not in {"cjk", "unencodable"}:
        raise ValueError(f"unknown mapping policy: {policy}")
    if policy == "cjk" and is_cjk(ch):
        return True
    try:
        ch.encode(encoding, errors="strict")
    except UnicodeEncodeError:
        return True
    return False


def is_sjis_lead(value: int) -> bool:
    return 0x81 <= value <= 0x9F or 0xE0 <= value <= 0xFC


def is_sjis_trail(value: int) -> bool:
    return 0x40 <= value <= 0x7E or 0x80 <= value <= 0xFC


def jis_to_sjis(jis1: int, jis2: int) -> tuple[int, int]:
    if not (0x21 <= jis1 <= 0x7E and 0x21 <= jis2 <= 0x7E):
        raise FontToolError(f"JIS bytes out of range: {jis1:02X}{jis2:02X}")
    lead = ((jis1 + 1) // 2) + (0x70 if jis1 <= 0x5E else 0xB0)
    if jis1 & 1:
        trail = jis2 + 0x1F + (1 if jis2 >= 0x60 else 0)
    else:
        trail = jis2 + 0x7E
    return lead, trail


def sjis_to_jis(lead: int, trail: int) -> tuple[int, int]:
    if not (0x81 <= lead <= 0x9F or 0xE0 <= lead <= 0xEF):
        raise FontToolError(f"SJIS lead is outside JIS X 0208: {lead:02X}")
    if not is_sjis_trail(trail):
        raise FontToolError(f"invalid SJIS trail: {trail:02X}")
    jis1 = (lead - (0x70 if lead <= 0x9F else 0xB0)) * 2 - 1
    if trail >= 0x9F:
        jis1 += 1
        jis2 = trail - 0x7E
    else:
        jis2 = trail - (0x20 if trail >= 0x80 else 0x1F)
    if not (0x21 <= jis1 <= 0x7E and 0x21 <= jis2 <= 0x7E):
        raise FontToolError(f"SJIS pair does not map to JIS X 0208: {lead:02X}{trail:02X}")
    return jis1, jis2


class FontEntry(TypedDict):
    char: str
    unicode: str
    code: str
    jis: str
    original: str | None
    cell_x: int
    cell_y: int
    glyph_x: int
    glyph_y: int
    locked: bool
    allocation_source: str


class Allocation(TypedDict):
    policy: str
    incremental: bool
    used_slots: int
    reserved_slots: int
    reserved_codes: list[str]
    available_slots: int


class FontMapData(TypedDict):
    format: str
    layout: dict[str, object]
    allocation: Allocation
    entries: list[FontEntry]


@dataclass(frozen=True)
class FontSlot:
    code: bytes
    jis1: int
    jis2: int
    original: str | None
    cell_x: int
    cell_y: int
    glyph_x: int
    glyph_y: int

    def to_entry(self, ch: str, source: str) -> FontEntry:
        return {
            "char": ch,
            "unicode": f"U+{ord(ch):04X}",
            "code": self.code.hex().upper(),
            "jis": f"{self.jis1:02X}{self.jis2:02X}",
            "original": self.original,
            "cell_x": self.cell_x,
            "cell_y": self.cell_y,
            "glyph_x": self.glyph_x,
            "glyph_y": self.glyph_y,
            "locked": True,
            "allocation_source": source,
        }


def slot_for_jis(layout: FontLayout, jis1: int, jis2: int) -> FontSlot:
    lead, trail = jis_to_sjis(jis1, jis2)
    code = bytes((lead, trail))
    try:
        original = code.decode(layout.fallback_encoding, errors="strict")
    except UnicodeDecodeError:
        original = None
    if original is not None and len(original) != 1:
        original = None
    cell_x, cell_y = layout.cell_coords(jis1, jis2)
    glyph_x, glyph_y = layout.glyph_coords(jis1, jis2)
    return FontSlot(code, jis1, jis2, original, cell_x, cell_y, glyph_x, glyph_y)


def iter_font_slots(layout: FontLayout, donor_policy: str = "assigned-cjk") -> Iterator[FontSlot]:
    """Yield allocatable cells in stable atlas row-major order."""
    if donor_policy not in {"assigned-cjk", "assigned", "all"}:
        raise FontToolError(f"unknown donor policy: {donor_policy}")
    for jis2 in range(layout.jis2_start, layout.jis2_end + 1):
        for jis1 in range(layout.jis1_start, layout.jis1_end + 1):
            slot = slot_for_jis(layout, jis1, jis2)
            if donor_policy == "assigned-cjk" and (
                slot.original is None or not is_cjk(slot.original)
            ):
                continue
            if donor_policy == "assigned" and slot.original is None:
                continue
            yield slot


@dataclass(frozen=True)
class FontMap:
    layout: FontLayout
    entries: tuple[FontEntry, ...]
    char_to_bytes: Mapping[str, bytes]
    bytes_to_char: Mapping[bytes, str]
    donor_policy: str = "assigned-cjk"
    reserved_codes: tuple[bytes, ...] = ()

    def __contains__(self, ch: object) -> bool:
        return ch in self.char_to_bytes

    def __len__(self) -> int:
        return len(self.entries)

    def to_data(self) -> FontMapData:
        capacity = sum(1 for _ in iter_font_slots(self.layout, self.donor_policy))
        reserved = tuple(dict.fromkeys(self.reserved_codes))
        return {
            "format": MAP_FORMAT,
            "layout": self.layout.to_data(),
            "allocation": {
                "policy": self.donor_policy,
                "incremental": True,
                "used_slots": len(self.entries),
                "reserved_slots": len(reserved),
                "reserved_codes": [code.hex().upper() for code in reserved],
                "available_slots": capacity - len(self.entries) - len(reserved),
            },
            "entries": [entry.copy() for entry in self.entries],
        }


def _entry_value(entry: Mapping[str, object], current: str, legacy: str) -> object:
    if current in entry:
        return entry[current]
    return entry.get(legacy)


def font_map_from_data(data: object) -> FontMap:
    if not isinstance(data, Mapping):
        raise FontToolError("font map root must be a JSON object")
    file_format = data.get("format")
    if file_format != MAP_FORMAT:
        raise FontToolError(f"unsupported font map format: {file_format!r}")
    layout = FontLayout.from_data(data.get("layout"))
    allocation = data.get("allocation", {})
    donor_policy = "assigned-cjk"
    reserved_codes: list[bytes] = []
    if isinstance(allocation, Mapping):
        raw_policy = allocation.get("policy")
        if raw_policy in {"assigned-cjk", "assigned", "all"}:
            donor_policy = str(raw_policy)
        raw_reserved = allocation.get("reserved_codes", [])
        if not isinstance(raw_reserved, list):
            raise FontToolError("font map reserved_codes must be a list")
        for value in raw_reserved:
            if not isinstance(value, str):
                raise FontToolError("font map reserved code must be hexadecimal text")
            try:
                code = bytes.fromhex(value)
            except ValueError as exc:
                raise FontToolError(f"invalid reserved code: {value!r}") from exc
            if len(code) != 2:
                raise FontToolError(f"reserved code must contain two bytes: {value!r}")
            jis1, jis2 = sjis_to_jis(code[0], code[1])
            if not layout.contains_jis(jis1, jis2):
                raise FontToolError(f"reserved code is outside the layout: {value!r}")
            if code not in reserved_codes:
                reserved_codes.append(code)
    raw_entries = data.get("entries")
    if not isinstance(raw_entries, list):
        raise FontToolError("font map entries must be a list")
    entries: list[FontEntry] = []
    char_to_bytes: dict[str, bytes] = {}
    bytes_to_char: dict[bytes, str] = {}
    for index, raw in enumerate(raw_entries):
        if not isinstance(raw, Mapping):
            raise FontToolError(f"font map entry {index} must be an object")
        ch = raw.get("char")
        if not isinstance(ch, str) or len(ch) != 1:
            raise FontToolError(f"font map entry {index} char must be one scalar")
        code_text = _entry_value(raw, "code", "encoded")
        if not isinstance(code_text, str):
            raise FontToolError(f"font map entry for {ch!r} has no hexadecimal code")
        try:
            code = bytes.fromhex(code_text)
        except ValueError as exc:
            raise FontToolError(f"font map entry for {ch!r} has invalid code") from exc
        if len(code) != 2:
            raise FontToolError(f"font map entry for {ch!r} must use two bytes")
        jis1, jis2 = sjis_to_jis(code[0], code[1])
        if not layout.contains_jis(jis1, jis2):
            raise FontToolError(f"font map entry for {ch!r} is outside the layout")
        expected_slot = slot_for_jis(layout, jis1, jis2)
        normalized = expected_slot.to_entry(ch, str(raw.get("allocation_source", "loaded")))
        normalized["locked"] = bool(raw.get("locked", True))
        declared_jis = _entry_value(raw, "jis", "jis_bytes")
        if declared_jis is not None and str(declared_jis).upper() != normalized["jis"]:
            raise FontToolError(f"font map entry for {ch!r} has inconsistent JIS bytes")
        declared_original = _entry_value(raw, "original", "original_char")
        if declared_original is not None and declared_original != expected_slot.original:
            raise FontToolError(f"font map entry for {ch!r} has inconsistent original character")
        if ch in char_to_bytes:
            raise FontToolError(f"duplicate mapped character: {ch!r}")
        owner = bytes_to_char.get(code)
        if owner is not None:
            raise FontToolError(f"mapped code {code.hex().upper()} is shared by {owner!r} and {ch!r}")
        entries.append(normalized)
        char_to_bytes[ch] = code
        bytes_to_char[code] = ch
    collisions = sorted(set(bytes_to_char) & set(reserved_codes))
    if collisions:
        raise FontToolError(
            "mapped codes are also reserved: "
            + ", ".join(code.hex().upper() for code in collisions)
        )
    return FontMap(
        layout,
        tuple(entries),
        char_to_bytes,
        bytes_to_char,
        donor_policy,
        tuple(reserved_codes),
    )


def load_font_map(path: str | Path) -> FontMap:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise FontToolError(f"cannot read font map {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise FontToolError(f"invalid JSON in font map {path}: {exc}") from exc
    return font_map_from_data(data)


def build_font_map(
    characters: Iterable[str],
    layout: FontLayout,
    *,
    existing: FontMap | None = None,
    donor_policy: str = "assigned-cjk",
    explicit_targets: Mapping[str, str | bytes] | None = None,
    reserved_codes: Iterable[str | bytes] | None = None,
) -> tuple[FontMap, list[str]]:
    """Stably append characters to a map and return the new map plus additions."""
    if existing is not None:
        if existing.layout != layout:
            raise FontToolError("existing map layout differs from the requested layout")
        if existing.donor_policy != donor_policy:
            raise FontToolError("existing map donor policy differs from the requested policy")
    slots = list(iter_font_slots(layout, donor_policy))
    by_code = {slot.code: slot for slot in slots}
    reserved: list[bytes] = list(existing.reserved_codes if existing else ())
    for value in reserved_codes or ():
        try:
            code = value if isinstance(value, bytes) else bytes.fromhex(value)
        except ValueError as exc:
            raise FontToolError(f"invalid reserved code: {value!r}") from exc
        if code not in by_code:
            shown = code.hex().upper()
            raise FontToolError(f"reserved code {shown} is not available under {donor_policy}")
        if code not in reserved:
            reserved.append(code)
    targets: dict[str, bytes] = {}
    for ch, value in (explicit_targets or {}).items():
        if not isinstance(ch, str) or len(ch) != 1:
            raise FontToolError(f"explicit target key is not one character: {ch!r}")
        try:
            code = value if isinstance(value, bytes) else bytes.fromhex(value)
        except ValueError as exc:
            raise FontToolError(f"invalid explicit code for {ch!r}: {value!r}") from exc
        if code not in by_code:
            shown = code.hex().upper()
            raise FontToolError(f"explicit code {shown} is not available under {donor_policy}")
        if code in reserved:
            raise FontToolError(f"explicit code {code.hex().upper()} is reserved")
        targets[ch] = code

    entries = [entry.copy() for entry in (existing.entries if existing else ())]
    char_to_bytes = dict(existing.char_to_bytes if existing else {})
    bytes_to_char = dict(existing.bytes_to_char if existing else {})
    reserved_owners = set(reserved) & set(bytes_to_char)
    if reserved_owners:
        raise FontToolError(
            "cannot reserve codes already present in the existing map: "
            + ", ".join(code.hex().upper() for code in sorted(reserved_owners))
        )
    for ch, code in targets.items():
        previous = char_to_bytes.get(ch)
        if previous is not None and previous != code:
            raise FontToolError(f"stable map forbids changing {ch!r} from {previous.hex().upper()}")
        owner = bytes_to_char.get(code)
        if owner is not None and owner != ch:
            raise FontToolError(f"explicit code {code.hex().upper()} is already owned by {owner!r}")

    requested: list[str] = []
    seen: set[str] = set()
    for ch in characters:
        validate_scalar(ch)
        if ch not in seen:
            requested.append(ch)
            seen.add(ch)
    unavailable = (
        set(bytes_to_char)
        | set(reserved)
        | {code for ch, code in targets.items() if ch not in char_to_bytes}
    )
    automatic = (slot for slot in slots if slot.code not in unavailable)
    added: list[str] = []
    for ch in requested:
        if ch in char_to_bytes:
            continue
        if ch in targets:
            slot = by_code[targets[ch]]
            source = "explicit"
        else:
            try:
                slot = next(automatic)
            except StopIteration as exc:
                raise FontToolError(f"font map exceeds its {len(slots)} allocatable cells") from exc
            source = "stable-append"
        entries.append(slot.to_entry(ch, source))
        char_to_bytes[ch] = slot.code
        bytes_to_char[slot.code] = ch
        added.append(ch)
    result = FontMap(
        layout,
        tuple(entries),
        char_to_bytes,
        bytes_to_char,
        donor_policy,
        tuple(reserved),
    )
    # Construction preserves the same slot/identity contract as the file loader.
    return result, added


def encode_text(
    text: str,
    font_map: FontMap,
    *,
    fallback_encoding: str | None = None,
    mapping_policy: str = "cjk",
) -> bytes:
    """Encode text, giving mapped characters precedence over the native codec."""
    encoding = sjis_codec(fallback_encoding) if fallback_encoding else font_map.layout.fallback_encoding
    output = bytearray()
    for ch in text:
        validate_scalar(ch)
        mapped = font_map.char_to_bytes.get(ch)
        if mapped is not None:
            output.extend(mapped)
            continue
        if requires_mapping(ch, encoding, mapping_policy):
            raise MappingError(f"character is not in font map: {ch} U+{ord(ch):04X}")
        try:
            native = ch.encode(encoding, errors="strict")
        except UnicodeEncodeError as exc:
            raise MappingError(f"character cannot be encoded as {encoding}: {ch} U+{ord(ch):04X}") from exc
        if native in font_map.bytes_to_char:
            raise MappingError(f"native code {native.hex()} for {ch!r} belongs to {font_map.bytes_to_char[native]!r}")
        output.extend(native)
    return bytes(output)


def decode_text(
    data: bytes,
    font_map: FontMap,
    *,
    fallback_encoding: str | None = None,
    errors: str = "strict",
) -> str:
    """Decode mapped pairs first, then use the native Shift-JIS-compatible codec."""
    if errors not in {"strict", "replace"}:
        raise ValueError("errors must be 'strict' or 'replace'")
    encoding = sjis_codec(fallback_encoding) if fallback_encoding else font_map.layout.fallback_encoding
    output: list[str] = []
    index = 0
    while index < len(data):
        pair = data[index : index + 2]
        mapped = font_map.bytes_to_char.get(pair)
        if mapped is not None:
            output.append(mapped)
            index += 2
            continue
        width = 2 if is_sjis_lead(data[index]) and index + 1 < len(data) else 1
        raw = data[index : index + width]
        try:
            output.append(raw.decode(encoding, errors="strict"))
        except UnicodeDecodeError as exc:
            if errors == "strict":
                raise MappingError(f"cannot decode {raw.hex().upper()} at byte {index}") from exc
            output.append("\uFFFD")
        index += width
    return "".join(output)


def atomic_write(path: str | Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_json(path: str | Path, data: object) -> None:
    atomic_write(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


class Bmp1Image:
    """Mutable uncompressed 1-bpp BMP that preserves all non-pixel bytes."""

    def __init__(
        self,
        data: bytearray,
        pixel_offset: int,
        width: int,
        height: int,
        stride: int,
        black_bit: int,
    ) -> None:
        self.data = data
        self.pixel_offset = pixel_offset
        self.width = width
        self.height = height
        self.stride = stride
        self.black_bit = black_bit
        self.white_bit = 1 - black_bit

    @property
    def abs_width(self) -> int:
        return abs(self.width)

    @property
    def abs_height(self) -> int:
        return abs(self.height)

    @classmethod
    def load(cls, path: str | Path) -> "Bmp1Image":
        path = Path(path)
        try:
            data = bytearray(path.read_bytes())
        except OSError as exc:
            raise FontToolError(f"cannot read BMP {path}: {exc}") from exc
        if len(data) < 62 or data[:2] != b"BM":
            raise FontToolError(f"not a BMP file: {path}")
        pixel_offset = int.from_bytes(data[10:14], "little")
        dib_size = int.from_bytes(data[14:18], "little")
        if dib_size < 40 or 14 + dib_size + 8 > len(data):
            raise FontToolError(f"unsupported BMP header: {path}")
        width = int.from_bytes(data[18:22], "little", signed=True)
        height = int.from_bytes(data[22:26], "little", signed=True)
        planes = int.from_bytes(data[26:28], "little")
        bpp = int.from_bytes(data[28:30], "little")
        compression = int.from_bytes(data[30:34], "little")
        if planes != 1 or bpp != 1 or compression != 0:
            raise FontToolError("BMP must be uncompressed 1-bpp with one plane")
        stride = ((abs(width) + 31) // 32) * 4
        if pixel_offset + stride * abs(height) > len(data):
            raise FontToolError(f"truncated BMP pixel data: {path}")
        palette_offset = 14 + dib_size
        brightness: list[int] = []
        for index in range(2):
            blue, green, red = data[palette_offset + index * 4 : palette_offset + index * 4 + 3]
            brightness.append(red * 299 + green * 587 + blue * 114)
        return cls(data, pixel_offset, width, height, stride, 0 if brightness[0] <= brightness[1] else 1)

    def require_layout(self, layout: FontLayout) -> None:
        if (self.abs_width, self.abs_height) != (layout.image_width, layout.image_height):
            raise FontToolError(
                f"BMP is {self.abs_width}x{self.abs_height}; layout expects "
                f"{layout.image_width}x{layout.image_height}"
            )

    def _row_offset(self, y: int) -> int:
        if not 0 <= y < self.abs_height:
            raise FontToolError(f"BMP y is out of range: {y}")
        physical_y = self.abs_height - 1 - y if self.height > 0 else y
        return self.pixel_offset + physical_y * self.stride

    def get_bit(self, x: int, y: int) -> int:
        if not 0 <= x < self.abs_width:
            raise FontToolError(f"BMP x is out of range: {x}")
        offset = self._row_offset(y) + x // 8
        return (self.data[offset] >> (7 - x % 8)) & 1

    def set_bit(self, x: int, y: int, value: int) -> None:
        if value not in {0, 1}:
            raise ValueError("BMP bit must be zero or one")
        if not 0 <= x < self.abs_width:
            raise FontToolError(f"BMP x is out of range: {x}")
        offset = self._row_offset(y) + x // 8
        mask = 1 << (7 - x % 8)
        if value:
            self.data[offset] |= mask
        else:
            self.data[offset] &= ~mask & 0xFF

    def clear(self, x: int, y: int, width: int, height: int) -> None:
        for yy in range(y, y + height):
            for xx in range(x, x + width):
                self.set_bit(xx, yy, self.white_bit)

    def blit_mask(self, x: int, y: int, rows: Sequence[Sequence[bool]]) -> None:
        for yy, row in enumerate(rows):
            for xx, black in enumerate(row):
                self.set_bit(x + xx, y + yy, self.black_bit if black else self.white_bit)

    def black_pixels(self, x: int, y: int, width: int, height: int) -> int:
        return sum(
            self.get_bit(xx, yy) == self.black_bit
            for yy in range(y, y + height)
            for xx in range(x, x + width)
        )

    def write(self, path: str | Path) -> None:
        atomic_write(path, bytes(self.data))


def _pixels(image: Bmp1Image) -> tuple[bytes, int, bool, bool]:
    start = image.pixel_offset
    return (bytes(memoryview(image.data)[start:start + image.stride * image.abs_height]),
            image.stride, image.height > 0, bool(image.black_bit))


def _bitmap_backend():
    # This library is also used outside the skill bundle by standalone adapters.
    skills = Path(__file__).resolve().parent.parent.parent.parent
    runtime = skills / "pc98-runtime"
    if not (runtime / "pc98_toolkit/native.py").is_file():
        if os.environ.get("PC98_BACKEND", "auto") not in ("python", "auto"):
            raise FontToolError("standalone bitmap validation requires Python backend")
        return None
    if str(runtime) not in sys.path:
        sys.path.insert(0, str(runtime))
    from pc98_toolkit.native import resolve
    try:
        return resolve("verify_bitmap", skills)
    except ValueError as exc:
        raise FontToolError(str(exc)) from exc


def verify_bmp(
    font_map: FontMap,
    rendered: Bmp1Image,
    template: Bmp1Image | None = None,
) -> dict[str, object]:
    """Verify dimensions, non-empty glyphs, and optional template protection."""
    rendered.require_layout(font_map.layout)
    if template is not None:
        template.require_layout(font_map.layout)
    fn = _bitmap_backend()
    if fn:
        positions = [(e["glyph_x"], e["glyph_y"]) for e in font_map.entries]
        try:
            indices, changed, outside = fn(
                _pixels(rendered), _pixels(template) if template is not None else None,
                rendered.abs_width, rendered.abs_height, font_map.layout.glyph_width,
                font_map.layout.glyph_height, positions)
        except ValueError as exc:
            raise FontToolError(str(exc)) from exc
        return {"ok": not indices and outside == 0, "mapped_glyphs": len(font_map),
                "empty_glyphs": [str(font_map.entries[i]["char"]) for i in indices],
                "changed_pixels": changed, "outside_glyph_changes": outside}

    empty: list[str] = []
    allowed: set[tuple[int, int]] = set()
    for entry in font_map.entries:
        ch = str(entry["char"])
        x = entry["glyph_x"]
        y = entry["glyph_y"]
        if rendered.black_pixels(x, y, font_map.layout.glyph_width, font_map.layout.glyph_height) == 0:
            empty.append(ch)
        if template is not None:
            allowed.update(
                (xx, yy)
                for yy in range(y, y + font_map.layout.glyph_height)
                for xx in range(x, x + font_map.layout.glyph_width)
            )
    outside_changes = 0
    changed_pixels = 0
    if template is not None:
        for y in range(rendered.abs_height):
            for x in range(rendered.abs_width):
                if (rendered.get_bit(x, y) == rendered.black_bit) != (template.get_bit(x, y) == template.black_bit):
                    changed_pixels += 1
                    if (x, y) not in allowed:
                        outside_changes += 1
    return {
        "ok": not empty and outside_changes == 0,
        "mapped_glyphs": len(font_map),
        "empty_glyphs": empty,
        "changed_pixels": changed_pixels,
        "outside_glyph_changes": outside_changes,
    }
