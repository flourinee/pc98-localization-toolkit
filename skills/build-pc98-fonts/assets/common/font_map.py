# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TypedDict

from pc98_toolkit.font_codec import decode_mapped_text, encode_mapped_text

from .sjis import FontToolError, is_cjk, jis_to_sjis, sjis_codec, sjis_to_jis, validate_scalar

MAP_FORMAT = "pc98_font_map_v1"
REQUIRED_CHARS_FORMAT = "pc98_required_chars_v1"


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
        return self.jis1_start <= jis1 <= self.jis1_end and self.jis2_start <= jis2 <= self.jis2_end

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
            raise FontToolError("explicit layout is missing required fields: " + ", ".join(sorted(missing)))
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
            if donor_policy == "assigned-cjk" and (slot.original is None or not is_cjk(slot.original)):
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


def _parse_allocation(allocation: object, layout: FontLayout) -> tuple[str, list[bytes]]:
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
    return donor_policy, reserved_codes


def font_map_from_data(data: object) -> FontMap:
    if not isinstance(data, Mapping):
        raise FontToolError("font map root must be a JSON object")
    file_format = data.get("format")
    if file_format != MAP_FORMAT:
        raise FontToolError(f"unsupported font map format: {file_format!r}")
    layout = FontLayout.from_data(data.get("layout"))
    donor_policy, reserved_codes = _parse_allocation(data.get("allocation", {}), layout)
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
        raise FontToolError("mapped codes are also reserved: " + ", ".join(code.hex().upper() for code in collisions))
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


def _resolve_build_constraints(
    existing: FontMap | None,
    by_code: Mapping[bytes, object],
    donor_policy: str,
    explicit_targets: Mapping[str, str | bytes] | None,
    reserved_codes: Iterable[str | bytes] | None,
) -> tuple[list[bytes], dict[str, bytes]]:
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
    return reserved, targets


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
    reserved, targets = _resolve_build_constraints(existing, by_code, donor_policy, explicit_targets, reserved_codes)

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
    unavailable = set(bytes_to_char) | set(reserved) | {code for ch, code in targets.items() if ch not in char_to_bytes}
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
    text: str, font_map: FontMap, *, fallback_encoding: str | None = None, mapping_policy: str = "cjk"
) -> bytes:
    encoding = sjis_codec(fallback_encoding) if fallback_encoding else font_map.layout.fallback_encoding
    return encode_mapped_text(text, font_map, fallback_encoding=encoding, mapping_policy=mapping_policy)


def decode_text(data: bytes, font_map: FontMap, *, fallback_encoding: str | None = None, errors: str = "strict") -> str:
    encoding = sjis_codec(fallback_encoding) if fallback_encoding else font_map.layout.fallback_encoding
    return decode_mapped_text(data, font_map, fallback_encoding=encoding, errors=errors)
