# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

import codecs
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .errors import ToolkitError
from .io import read_json


class FontToolError(ToolkitError, RuntimeError):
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


def validate_scalar(ch: str, *, allowed_controls: str = "") -> None:
    if len(ch) != 1:
        raise MappingError("expected one Unicode scalar")
    if ch in allowed_controls:
        return
    category = unicodedata.category(ch)
    if (
        ord(ch) < 0x20
        or ord(ch) == 0x7F
        or category in {"Cf", "Cs", "Co"}
        or category.startswith("M")
        or ch == "\ufffd"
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
    # The validated SJIS ranges above map bijectively to all 94 x 94 JIS cells.
    return jis1, jis2


class CodeMap(Protocol):
    @property
    def char_to_bytes(self) -> Mapping[str, bytes]: ...
    @property
    def bytes_to_char(self) -> Mapping[bytes, str]: ...


@dataclass(frozen=True)
class LoadedFontMap:
    char_to_bytes: dict[str, bytes]
    bytes_to_char: dict[bytes, str]

    @classmethod
    def from_mapping(cls, codes: Mapping[str, bytes]) -> LoadedFontMap:
        reverse: dict[bytes, str] = {}
        for ch, raw in codes.items():
            validate_scalar(ch)
            if not raw or raw in reverse:
                raise MappingError(f"empty or duplicate mapped code {raw.hex()} for {ch!r}")
            reverse[raw] = ch
        return cls(dict(codes), reverse)


def load_map(path: Path | None) -> LoadedFontMap:
    if path is None:
        return LoadedFontMap({}, {})
    data = read_json(path)
    if not isinstance(data, dict) or not data:
        raise MappingError(f"invalid character map: {path}")
    entries = data.get("entries", [{"char": k, "code": v} for k, v in data.items()])
    if not isinstance(entries, list) or not entries:
        raise MappingError("expected nonempty mapping entries")
    result: dict[str, bytes] = {}
    for item in entries:
        if not isinstance(item, dict):
            raise MappingError("invalid mapping entry")
        ch = item.get("char") or item.get("character")
        fields = ("code", "code_hex", "sjis_hex", "bytes_hex", "encoded_hex")
        code = next((item.get(k) for k in fields if item.get(k)), None)
        if not isinstance(ch, str) or ch in result or not isinstance(code, str):
            raise MappingError(f"invalid or duplicate mapping for {ch!r}")
        result[ch] = bytes.fromhex(code)
    return LoadedFontMap.from_mapping(result)


def encode_mapped_text(
    text: str,
    font_map: CodeMap,
    *,
    fallback_encoding: str = "shift_jis",
    units: list[bytes] | None = None,
    mapping_policy: str = "cjk",
) -> bytes:
    """Encode text, giving mapped characters precedence over the native codec."""
    try:
        encoding = codecs.lookup(fallback_encoding).name
    except LookupError as exc:
        raise MappingError(f"unknown encoding: {fallback_encoding}") from exc
    if not font_map.char_to_bytes and encoding == "utf-8" and mapping_policy == "cjk":
        mapping_policy = "unencodable"
    output = bytearray()
    # Only reuse successful conversions within this call and its exact map/policy.
    encoded: dict[str, bytes] = {}
    for ch in text:
        cached = encoded.get(ch)
        if cached is not None:
            output.extend(cached)
            if units is not None:
                units.append(cached)
            continue
        validate_scalar(ch, allowed_controls="\r\n\t")
        mapped = font_map.char_to_bytes.get(ch)
        if mapped is not None:
            if units is not None:
                units.append(mapped)
            output.extend(mapped)
            if len(encoded) < 256:
                encoded[ch] = mapped
            continue
        if requires_mapping(ch, encoding, mapping_policy):
            raise MappingError(f"character is not in font map: {ch} U+{ord(ch):04X}")
        try:
            native = ch.encode(encoding, errors="strict")
        except UnicodeEncodeError as exc:
            raise MappingError(f"character cannot be encoded as {encoding}: {ch} U+{ord(ch):04X}") from exc
        if native in font_map.bytes_to_char:
            raise MappingError(f"native code {native.hex()} for {ch!r} belongs to {font_map.bytes_to_char[native]!r}")
        if units is not None:
            units.append(native)
        output.extend(native)
        if len(encoded) < 256:
            encoded[ch] = native
    return bytes(output)


def decode_mapped_text(
    data: bytes,
    font_map: CodeMap,
    *,
    fallback_encoding: str = "shift_jis",
    errors: str = "strict",
) -> str:
    """Decode mapped pairs first, then use the native Shift-JIS-compatible codec."""
    if errors not in {"strict", "replace"}:
        raise ValueError("errors must be 'strict' or 'replace'")
    encoding = fallback_encoding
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
            output.append("\ufffd")
        index += width
    return "".join(output)
