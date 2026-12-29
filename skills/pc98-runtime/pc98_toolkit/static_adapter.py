# SPDX-License-Identifier: GPL-2.0-only
"""Generate an EngineAdapter from ordered, recovered opcode rules."""
from __future__ import annotations

import codecs
from collections.abc import Sequence
from typing import Any

from .address_fields import verify_fields
from .contracts import TextFile
from .engine_adapter import EngineAdapter, Reference, StructuralFixup, Token
from .errors import AdapterError
from .font_codec import is_sjis_lead, is_sjis_trail
from .static_op_spec import INTEGER_TYPES, LoadedSpec, load_spec, require


def in_ranges(value: int, ranges: list[list[int]]) -> bool:
    return any(first <= value <= last for first, last in ranges)


def _string_end(data: bytes, start: int, terminator: bytes, encoding: str) -> int:
    """A trail byte (e.g. the 5C in CP932 815C) cannot start a delimiter."""
    if not is_sjis_trail(terminator[0]) or codecs.lookup(encoding).name not in {
            "cp932", "shift_jis", "shift_jis_2004", "shift_jisx0213", "ascii"}:
        return data.find(terminator, start)
    cursor = start
    while cursor < len(data):
        if data.startswith(terminator, cursor):
            return cursor
        cursor += 2 if is_sjis_lead(data[cursor]) else 1
    return -1


class SpecAdapter(EngineAdapter):
    def __init__(self, spec: LoadedSpec, stream_id: str = "stream", *, direct_relocation: bool = False) -> None:
        self.spec = spec
        self.direct_relocation = direct_relocation
        self.adapter_id = spec.data["adapter_id"]
        self.encoding = spec.data["encoding"]
        self.stream_id = stream_id
        self.rules = {rule["name"]: rule for rule in spec.data["rules"]}
        self.matchers = [(rule, bytes.fromhex(rule["match"]["hex"]) if "hex" in rule["match"] else None)
                         for rule in spec.data["rules"]]
        self.address_rules = {rule["name"] for rule in self.rules.values()
                              if any("target" in operand for operand in rule["operands"])
                              or (rule["semantics"] is not None and
                                  rule["semantics"]["flow"]["type"] in ("jump", "branch", "call"))}

    def decode_next(self, data: bytes, offset: int, state: dict[str, Any]) -> Token:
        for rule, prefix in self.matchers:
            if (prefix is not None and data.startswith(prefix, offset)) or (
                    prefix is None and in_ranges(data[offset], rule["match"]["ranges"])):
                try:
                    return self._decode(rule, len(prefix) if prefix is not None else 1, data, offset, state)
                except (UnicodeError, OverflowError) as error:
                    raise AdapterError(f"{rule['name']} at 0x{offset:X}: {error}") from error
        return Token("unknown", offset, 1, data[offset:offset + 1], name="unknown",
                     metadata={"id": self._identity("unknown", state)})

    def _identity(self, rule: str, state: dict[str, Any]) -> str:
        count = state.get(rule, 0)
        state[rule] = count + 1
        return f"{self.stream_id}:{rule}:{count}"

    def _decode(self, rule: dict[str, Any], prefix_size: int, data: bytes, offset: int, state: dict[str, Any]) -> Token:
        cursor = offset + prefix_size
        parameters: dict[str, Any] = {}
        locations: dict[str, int] = {}
        text, codec = "", ""
        unit = rule.get("text", {})
        if "length" in unit:
            cursor = offset + unit["length"]
            require(cursor <= len(data), f"truncated text unit at 0x{offset:X}")
            raw = data[offset:cursor]
            if "trail_ranges" in unit:
                require(all(in_ranges(byte, unit["trail_ranges"]) for byte in raw[1:]),
                        f"invalid text trail byte at 0x{offset:X}")
            codec = unit.get("encoding", self.encoding)
            text = raw.decode(codec, errors="strict")
        for operand in rule["operands"]:
            key, kind = operand["name"], operand["type"]
            if "target" in operand:
                locations[key] = cursor - offset
            if kind in INTEGER_TYPES:
                size, order, signed = INTEGER_TYPES[kind]
                require(cursor + size <= len(data), f"truncated {key} at 0x{offset:X}")
                parameters[key] = int.from_bytes(data[cursor:cursor + size], order, signed=signed)
                cursor += size
            else:
                if kind == "cstring":
                    terminator = bytes.fromhex(operand["terminator_hex"])
                    end = _string_end(data, cursor, terminator, operand.get("encoding", self.encoding))
                    require(end >= 0, f"unterminated {key} at 0x{offset:X}")
                    stop = end + len(terminator)
                else:
                    size = operand["length"]
                    if isinstance(size, dict):
                        size = parameters[size["param"]]
                    require(0 <= size <= len(data) - cursor, f"invalid/truncated {key} length at 0x{offset:X}")
                    end = stop = cursor + size
                value = data[cursor:end]
                parameters[key] = value.hex() if kind == "bytes" else value.decode(
                    operand.get("encoding", self.encoding), errors="strict")
                cursor = stop
                if unit.get("operand") == key:
                    text, codec = parameters[key], operand.get("encoding", self.encoding)
        return Token(rule["kind"], offset, cursor - offset, data[offset:cursor], name=rule["name"],
                     text=text, codec=codec, metadata={"id": self._identity(rule["name"], state),
                         "opcode": data[offset:offset + prefix_size].hex(), "parameters": parameters,
                         "address_offsets": locations})

    def encode_text(self, text: str, token: Token) -> bytes:
        rule = self.rules[token.name]
        description = rule["text"]
        if "length" in description:
            return text.encode(description.get("encoding", self.encoding), errors="strict")
        parameters = dict(token.metadata["parameters"])
        key = description["operand"]
        operand = next(item for item in rule["operands"] if item["name"] == key)
        value = text.encode(operand.get("encoding", self.encoding), errors="strict")
        if operand["type"] == "string":
            length = operand["length"]
            if isinstance(length, dict):
                count = length["param"]
                require(sum(item.get("length") == length for item in rule["operands"]) == 1,
                        "shared length fields require a project encoder")
                require(not any(item["name"] == count and "target" in item for item in rule["operands"]),
                        "length field also used as target requires a project encoder")
                parameters[count] = len(value)
            else:
                require(len(value) == length, "fixed string length changed")
        parameters[key] = text
        output = bytearray.fromhex(token.metadata["opcode"])
        for field in rule["operands"]:
            name, kind = field["name"], field["type"]
            if kind in INTEGER_TYPES:
                size, order, signed = INTEGER_TYPES[kind]
                try:
                    output.extend(parameters[name].to_bytes(size, order, signed=signed))
                except OverflowError as error:
                    raise AdapterError("encoded length exceeds operand width") from error
            else:
                raw = bytes.fromhex(parameters[name]) if kind == "bytes" else parameters[name].encode(
                    field.get("encoding", self.encoding), errors="strict")
                if kind == "cstring":
                    terminator = bytes.fromhex(field["terminator_hex"])
                    require(_string_end(raw + terminator, 0, terminator, field.get("encoding", self.encoding)) == len(raw),
                            "encoded text collides with string terminator")
                    raw += terminator
                output.extend(raw)
        return bytes(output)

    def target(self, token: Token, operand_name: str) -> int:
        rule = self.rules[token.name]
        operand = next(item for item in rule["operands"] if item["name"] == operand_name)
        target = operand["target"]
        base = {"file": 0, "instruction": token.offset, "next": token.offset + token.length}[target["base"]]
        destination: int = base + target.get("addend", 0) + token.metadata["parameters"][operand_name]
        return destination

    def references(self, data: bytes, *, tokens: Sequence[Token] | None = None) -> list[Reference]:
        tokens = self.parse(data) if tokens is None else tokens
        by_offset = {token.offset: token for token in tokens if token.kind != "unknown"}
        result = []
        for token in tokens:
            if token.kind == "unknown":
                continue
            for operand in self.rules[token.name]["operands"]:
                if "target" in operand:
                    target = self.target(token, operand["name"])
                    require(target in by_offset, f"target 0x{target:X} is not a known instruction boundary")
                    result.append(Reference(token.metadata["id"], operand["name"],
                                            by_offset[target].metadata["id"], base=operand["target"]["base"]))
        return result

    def validate_fixup(self, original: bytes, rebuilt: bytes, before: Token,
                       after: Token, fixup: StructuralFixup) -> None:
        # verify_fields compares every byte before the parent checks these receipts.
        require(fixup.reason == "direct-address" and bool(before.metadata["address_offsets"]),
                "unverified relocation type")

    def verify_rebuild(self, original: bytes, rebuilt: bytes, *, no_edit: bool = False,
                       fixups: tuple[StructuralFixup, ...] = (),
                       source_tokens: Sequence[Token] | None = None,
                       target_tokens: Sequence[Token] | None = None) -> None:
        require(self.spec.semantics_complete, "incomplete OP semantics cannot certify a generated adapter")
        before = self.parse(original) if source_tokens is None else source_tokens
        after = self.parse(rebuilt) if target_tokens is None else target_tokens
        require(not any(t.kind == "unknown" for t in (*before, *after)), "unknown bytes prevent generated OP acceptance")
        if any(token.name in self.address_rules for token in (*before, *after)):
            def layout(tokens: Sequence[Token]) -> list[tuple[str, str, int, int]]:
                return [(t.metadata["id"], t.kind, t.offset, t.length) for t in tokens]
            if self.direct_relocation or fixups:
                verify_fields(self, before, after)
            else:
                require(layout(before) == layout(after), "address-bearing stream layout changed; project relocation is required")
        super().verify_rebuild(original, rebuilt, no_edit=no_edit, fixups=fixups,
                               source_tokens=before, target_tokens=after)


def create_adapter(profile: dict[str, Any], file_entry: TextFile) -> SpecAdapter:
    spec = load_spec(profile["_paths"]["op_spec"])
    require(spec.data["adapter_id"] == profile["adapter_id"], "generated adapter revision differs from profile")
    require(spec.data["encoding"] == profile["encoding"], "generated adapter encoding differs from profile")
    return SpecAdapter(spec, file_entry["file"], direct_relocation=profile.get("relocation") == "direct-v1")
