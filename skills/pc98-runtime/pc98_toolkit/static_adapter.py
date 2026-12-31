# SPDX-License-Identifier: GPL-2.0-only
"""Generate an EngineAdapter from ordered, recovered opcode rules."""

from __future__ import annotations

import codecs
from collections.abc import Mapping, Sequence
from copy import copy
from pathlib import Path
from typing import Any

from .address_fields import PageBinding, checked_text_bytes, verify_fields
from .contracts import TextFile
from .engine_adapter import EngineAdapter, Reference, StructuralFixup, Token
from .errors import AdapterError
from .font_codec import (
    LoadedFontMap,
    MappingError,
    decode_mapped_text,
    encode_mapped_text,
    is_sjis_lead,
    is_sjis_trail,
    load_map,
    sjis_codec,
)
from .static_op_spec import INTEGER_TYPES, LoadedSpec, load_spec, require


def in_ranges(value: int, ranges: list[list[int]]) -> bool:
    return any(first <= value <= last for first, last in ranges)


def _string_end(data: bytes, start: int, terminator: bytes, encoding: str) -> int:
    """A trail byte (e.g. the 5C in CP932 815C) cannot start a delimiter."""
    if not is_sjis_trail(terminator[0]) or codecs.lookup(encoding).name not in {
        "cp932",
        "shift_jis",
        "shift_jis_2004",
        "shift_jisx0213",
        "ascii",
    }:
        return data.find(terminator, start)
    cursor = start
    while cursor < len(data):
        if data.startswith(terminator, cursor):
            return cursor
        cursor += 2 if is_sjis_lead(data[cursor]) else 1
    return -1


class SpecAdapter(EngineAdapter):
    def __init__(
        self,
        spec: LoadedSpec,
        stream_id: str = "stream",
        *,
        direct_relocation: bool = False,
        protected_offsets: Sequence[int] = (),
        external_links: Mapping[str, str] | None = None,
        font_map: LoadedFontMap | None = None,
    ) -> None:
        if font_map is not None:
            for code in font_map.bytes_to_char:
                require(
                    len(code) == 2 and is_sjis_lead(code[0]) and is_sjis_trail(code[1]),
                    f"expected a two-byte Shift-JIS font slot, got {code.hex()}",
                )
        self.font_map = font_map
        self._read_map: LoadedFontMap | None = None
        self.protected_offsets: Sequence[int] = tuple(protected_offsets)
        self.output_offsets: Sequence[int] = ()
        self._provisional = False
        self.external_links = dict(external_links or {})
        self.bindings: Mapping[tuple[str, str], PageBinding] = {}
        self.spec = spec
        self.direct_relocation = direct_relocation
        self.adapter_id = spec.data["adapter_id"]
        self.encoding = spec.data["encoding"]
        self.stream_id = stream_id
        self.rules = {rule["name"]: rule for rule in spec.data["rules"]}
        # Keep the declared order, including ranges interleaved with long prefixes.
        self.matchers: dict[int, list[tuple[dict[str, Any], bytes | None]]] = {}
        for rule in spec.data["rules"]:
            match = rule["match"]
            if "hex" in match:
                prefix = bytes.fromhex(match["hex"])
                self.matchers.setdefault(prefix[0], []).append((rule, prefix))
            else:
                for byte in {b for lo, hi in match["ranges"] for b in range(lo, hi + 1)}:
                    self.matchers.setdefault(byte, []).append((rule, None))
        self.address_rules = {
            rule["name"]
            for rule in self.rules.values()
            if any("target" in operand for operand in rule["operands"])
            or (rule["semantics"] is not None and rule["semantics"]["flow"]["type"] in ("jump", "branch", "call"))
        }

        self.text_runs: dict[str, str] = {}
        for rule in spec.data["rules"]:
            group = rule.get("text", {}).get("run")
            if group is not None:
                self.text_runs[rule["name"]] = group
                virtual = self.rules.setdefault(group, {**rule, "name": group, "evidence": []})
                virtual["evidence"] = list(dict.fromkeys([*virtual["evidence"], *rule["evidence"]]))

    def derive(
        self,
        *,
        stream_id: str | None = None,
        direct_relocation: bool | None = None,
        protected_offsets: Sequence[int] | None = None,
        external_links: Mapping[str, str] | None = None,
        output_offsets: Sequence[int] | None = None,
        bindings: Mapping[tuple[str, str], PageBinding] | None = None,
    ) -> SpecAdapter:
        """Share the validated rule tables without changing the caller's page settings."""
        result = copy(self)
        if stream_id is not None:
            result.stream_id = stream_id
        if direct_relocation is not None:
            result.direct_relocation = direct_relocation
        if protected_offsets is not None:
            result.protected_offsets = tuple(protected_offsets)
        if external_links is not None:
            result.external_links = dict(external_links)
        if output_offsets is not None:
            result.output_offsets = tuple(output_offsets)
        if bindings is not None:
            result.bindings = bindings
        return result

    def parse_output(self, data: bytes, *, protected_offsets: Sequence[int] | None = None) -> list[Token]:
        """Read the localized stream without changing how source and no-edit bytes are parsed."""
        if self.font_map is None and not self.text_runs:
            return self.parse(data)
        decoder = self.derive(protected_offsets=self.output_offsets if protected_offsets is None else protected_offsets)
        decoder._read_map = self.font_map
        decoder._provisional = protected_offsets is not None
        return decoder.parse(data)

    def _run_boundaries(self, units: Sequence[Token]) -> set[int]:
        # Branches late in the page can target earlier text. Inspect the entire
        # decoded table before joining, never the stale operands of a candidate.
        boundaries = set(self.protected_offsets)
        require(boundaries.issubset(t.offset for t in units), "protected offset is not a record boundary")
        if not self._provisional:
            for token in units:
                if token.name not in self.address_rules:
                    continue
                identity = token.metadata["id"]
                semantics = self.rules[token.name]["semantics"] or {}
                dest = semantics.get("flow", {}).get("target")
                if type(dest) is int and identity not in self.external_links:
                    boundaries.add(dest)
                for field in token.metadata["address_offsets"]:
                    if (identity, field) in self.bindings or (identity in self.external_links and field == dest):
                        continue
                    boundaries.add(self.target(token, field))
        return boundaries

    def parse(self, data: bytes) -> list[Token]:
        units = super().parse(data)
        if not self.text_runs:
            return units
        boundaries = self._run_boundaries(units)
        records: list[Token] = []
        counts: dict[str, Any] = {}
        index = 0
        while index < len(units):
            first = units[index]
            group = self.text_runs.get(first.name)
            index += 1
            if group is None:
                records.append(first)
                continue
            text = [first.text]
            while (
                index < len(units)
                and units[index].offset not in boundaries
                and self.text_runs.get(units[index].name) == group
            ):
                text.append(units[index].text)
                index += 1
            start, end = first.offset, units[index - 1].offset + units[index - 1].length
            records.append(
                Token(
                    "text",
                    start,
                    end - start,
                    data[start:end],
                    name=group,
                    text="".join(text),
                    codec=first.codec,
                    metadata={**first.metadata, "id": self._identity(group, counts), "opcode": ""},
                )
            )
        return records

    def _decode_text(self, value: bytes, codec: str) -> str:
        if self._read_map is None:
            return value.decode(codec, errors="strict")
        return decode_mapped_text(value, self._read_map, fallback_encoding=sjis_codec(codec))

    def decode_next(self, data: bytes, offset: int, state: dict[str, Any]) -> Token:
        for rule, prefix in self.matchers.get(data[offset], ()):
            if prefix is None or data.startswith(prefix, offset):
                try:
                    return self._decode(rule, len(prefix) if prefix is not None else 1, data, offset, state)
                except (UnicodeError, OverflowError, MappingError) as error:
                    raise AdapterError(f"{rule['name']} at 0x{offset:X}: {error}") from error
        return Token(
            "unknown",
            offset,
            1,
            data[offset : offset + 1],
            name="unknown",
            metadata={"id": self._identity("unknown", state)},
        )

    def _identity(self, rule: str, state: dict[str, Any]) -> str:
        count = state.get(rule, 0)
        state[rule] = count + 1
        return f"{self.stream_id}:{rule}:{count}"

    def _decode(self, rule: dict[str, Any], prefix_size: int, data: bytes, offset: int, state: dict[str, Any]) -> Token:
        cursor = offset + prefix_size
        parameters: dict[str, Any] = {}
        locations: dict[str, int] = {}
        integer_offsets: dict[str, int] = {}
        metadata: dict[str, Any] = {
            "id": self._identity(rule["name"], state),
            "opcode": data[offset : offset + prefix_size].hex(),
            "parameters": parameters,
            "address_offsets": locations,
        }
        text, codec = "", ""
        unit = rule.get("text", {})
        if "length" in unit:
            cursor = offset + unit["length"]
            require(cursor <= len(data), f"truncated text unit at 0x{offset:X}")
            raw = data[offset:cursor]
            if "trail_ranges" in unit:
                require(
                    all(in_ranges(byte, unit["trail_ranges"]) for byte in raw[1:]),
                    f"invalid text trail byte at 0x{offset:X}",
                )
            codec = unit.get("encoding", self.encoding)
            text = self._decode_text(raw, codec)
        for operand in rule["operands"]:
            key, kind = operand["name"], operand["type"]
            if "target" in operand:
                locations[key] = cursor - offset
            if kind in INTEGER_TYPES:
                size, order, signed = INTEGER_TYPES[kind]
                require(cursor + size <= len(data), f"truncated {key} at 0x{offset:X}")
                integer_offsets[key] = cursor - offset
                parameters[key] = int.from_bytes(data[cursor : cursor + size], order, signed=signed)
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
                if unit.get("operand") == key:
                    codec = operand.get("encoding", self.encoding)
                    text = parameters[key] = self._decode_text(value, codec)
                    metadata["text_span"] = (cursor - offset, end - offset)
                    if isinstance(operand.get("length"), dict):
                        metadata["length_offset"] = integer_offsets[operand["length"]["param"]]
                else:
                    parameters[key] = (
                        value.hex()
                        if kind == "bytes"
                        else value.decode(operand.get("encoding", self.encoding), errors="strict")
                    )
                cursor = stop
        return Token(
            rule["kind"],
            offset,
            cursor - offset,
            data[offset:cursor],
            name=rule["name"],
            text=text,
            codec=codec,
            metadata=metadata,
        )

    def encode_text(self, text: str, token: Token) -> bytes:
        if self.font_map is None:
            value = text.encode(token.codec, errors="strict")
        else:
            try:
                value = encode_mapped_text(text, self.font_map, fallback_encoding=sjis_codec(token.codec))
            except MappingError as error:
                raise AdapterError(f"{token.name} at 0x{token.offset:X}: {error}") from error
        if "text_span" not in token.metadata:
            return value
        # Splice only the translated field. Other strings may contain CP932 aliases
        # that do not round-trip through Python's canonical Unicode encoder.
        start, end = token.metadata["text_span"]
        output = bytearray(token.raw)
        rule = self.rules[token.name]
        fields = {item["name"]: item for item in rule["operands"]}
        operand = fields[rule["text"]["operand"]]
        if operand["type"] == "cstring":
            terminator = bytes.fromhex(operand["terminator_hex"])
            require(
                _string_end(value + terminator, 0, terminator, token.codec) == len(value),
                "encoded text collides with string terminator",
            )
        elif isinstance(operand["length"], dict):
            length = operand["length"]
            count = fields[length["param"]]
            require(
                sum(item.get("length") == length for item in rule["operands"]) == 1,
                "shared length fields require a project encoder",
            )
            require("target" not in count, "length field also used as target requires a project encoder")
            size, order, signed = INTEGER_TYPES[count["type"]]
            where = token.metadata["length_offset"]
            try:
                output[where : where + size] = len(value).to_bytes(size, order, signed=signed)
            except OverflowError as error:
                raise AdapterError("encoded length exceeds operand width") from error
        else:
            require(len(value) == operand["length"], "fixed string length changed")
        output[start:end] = value
        return bytes(output)

    def target(self, token: Token, operand_name: str) -> int:
        rule = self.rules[token.name]
        operand = next(item for item in rule["operands"] if item["name"] == operand_name)
        target = operand["target"]
        base = {"file": 0, "instruction": token.offset, "next": token.offset + token.length}[target["base"]]
        destination: int = base + target.get("addend", 0) + token.metadata["parameters"][operand_name]
        return destination

    def references(
        self, data: bytes, *, tokens: Sequence[Token] | None = None, rebuilt: bool = False
    ) -> list[Reference]:
        if tokens is None:
            tokens = self.parse_output(data) if rebuilt else self.parse(data)
        by_offset = {token.offset: token for token in tokens if token.kind != "unknown"}
        result = []
        for token in tokens:
            if token.kind == "unknown":
                continue
            for operand in self.rules[token.name]["operands"]:
                if "target" in operand:
                    target = self.target(token, operand["name"])
                    binding = self.bindings.get((token.metadata["id"], operand["name"]))
                    flow = (self.rules[token.name]["semantics"] or {}).get("flow", {})
                    require(
                        binding is not None
                        or token.metadata["id"] not in self.external_links
                        or flow.get("target") != operand["name"],
                        "unbound cross-page reference",
                    )
                    destinations: Mapping[int, Token] = by_offset
                    if binding is not None:
                        destinations = binding.after if rebuilt else binding.before
                    require(
                        target in destinations and destinations[target].kind != "unknown",
                        f"target 0x{target:X} is not a known instruction boundary",
                    )
                    result.append(
                        Reference(
                            token.metadata["id"],
                            operand["name"],
                            destinations[target].metadata["id"],
                            base=operand["target"]["base"],
                        )
                    )
        return result

    def reference_target_ids(self, data: bytes, *, tokens: Sequence[Token] | None = None) -> set[str]:
        identities = super().reference_target_ids(data, tokens=tokens)
        # Each incoming field shares the destination's binding. Keep the set local
        # so a later rebind cannot retain IDs from an earlier audit.
        visited: set[int] = set()
        for binding in self.bindings.values():
            if id(binding) in visited:
                continue
            visited.add(id(binding))
            for page in (binding.before, binding.after):
                identities.update(item.metadata["id"] for item in page.values())
        return identities

    def audited_text_bytes(self, token: Token, raw: bytes, current: Token | None) -> bytes:
        return checked_text_bytes(self, token, raw, current)

    def validate_fixup(
        self, original: bytes, rebuilt: bytes, before: Token, after: Token, fixup: StructuralFixup
    ) -> None:
        # verify_fields compares every byte before the parent checks these receipts.
        require(
            fixup.reason == "direct-address" and bool(before.metadata["address_offsets"]), "unverified relocation type"
        )

    def verify_rebuild(
        self,
        original: bytes,
        rebuilt: bytes,
        *,
        no_edit: bool = False,
        fixups: tuple[StructuralFixup, ...] = (),
        source_tokens: Sequence[Token] | None = None,
        target_tokens: Sequence[Token] | None = None,
    ) -> None:
        require(self.spec.semantics_complete, "incomplete OP semantics cannot certify a generated adapter")
        before = self.parse(original) if source_tokens is None else source_tokens
        after = target_tokens
        if after is None:
            after = self.parse(rebuilt) if no_edit else self.parse_output(rebuilt)
        require(
            not any(t.kind == "unknown" for t in (*before, *after)), "unknown bytes prevent generated OP acceptance"
        )
        if any(token.name in self.address_rules for token in (*before, *after)):

            def layout(tokens: Sequence[Token]) -> list[tuple[str, str, int, int]]:
                return [(t.metadata["id"], t.kind, t.offset, t.length) for t in tokens]

            if self.direct_relocation or fixups:
                verify_fields(self, before, after, no_edit=no_edit)
            else:
                require(
                    layout(before) == layout(after),
                    "address-bearing stream layout changed; project relocation is required",
                )
        super().verify_rebuild(
            original, rebuilt, no_edit=no_edit, fixups=fixups, source_tokens=before, target_tokens=after
        )


def create_adapter(profile: dict[str, Any], file_entry: TextFile) -> SpecAdapter:
    spec = load_spec(profile["_paths"]["op_spec"])
    require(spec.data["adapter_id"] == profile["adapter_id"], "generated adapter revision differs from profile")
    require(spec.data["encoding"] == profile["encoding"], "generated adapter encoding differs from profile")
    path = profile["_paths"].get("font_map")
    return SpecAdapter(
        spec,
        file_entry["file"],
        direct_relocation=profile.get("relocation") == "direct-v1",
        font_map=load_map(Path(path)) if path is not None else None,
    )
