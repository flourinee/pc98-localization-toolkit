# SPDX-License-Identifier: GPL-2.0-only
"""Compute and verify direct byte fields independently of the adapter and build entry points."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .engine_adapter import Token
from .errors import require
from .native import relocate_fields
from .static_op_spec import INTEGER_TYPES


@dataclass(frozen=True)
class PageBinding:
    """Both sides are indexed by real instruction starts on the destination page."""

    before: Mapping[int, Token]
    after: Mapping[int, Token]
    offsets: Mapping[int, int]


class AddressReader(Protocol):
    bindings: Mapping[tuple[str, str], PageBinding]
    rules: dict[str, Any]

    def target(self, token: Token, operand_name: str) -> int: ...


@dataclass(frozen=True)
class Pointer:
    offset: int
    width: int
    base: int = 0
    unit: int = 1
    signed: bool = False
    big: bool = False
    addend: int = 0

    def address(self, data: bytes) -> int:
        require(self.width in (1, 2, 4) and 0 <= self.offset <= len(data) - self.width, "pointer outside file")
        raw = data[self.offset : self.offset + self.width]
        return (
            self.base
            + self.addend
            + self.unit * int.from_bytes(raw, "big" if self.big else "little", signed=self.signed)
        )

    def field(self, target: int) -> tuple[int, int, int, bool, bool]:
        require(self.unit > 0, "invalid address unit")
        value, remainder = divmod(target - self.base - self.addend, self.unit)
        require(not remainder, "unaligned address")
        return self.offset, self.width, value, self.signed, self.big


def migrate_table(data: bytes, pointers: Sequence[Pointer], mapping: Mapping[int, int]) -> bytes:
    """For external consumers (including save slots) whose fields themselves do not move."""
    fields = []
    for pointer in pointers:
        old = pointer.address(data)
        require(old in mapping, f"unresolved external address: {old}")
        fields.append(pointer.field(mapping[old]))
    return relocate_fields(data, sorted(fields))


def _shape(tokens: Sequence[Token]) -> list[tuple[str, str]]:
    return [(t.metadata["id"], t.kind) for t in tokens]


def direct_fields(
    adapter: AddressReader, before: Sequence[Token], after: Sequence[Token], *, no_edit: bool = False
) -> list[tuple[int, int, int, bool, bool]]:
    require(_shape(before) == _shape(after), "ambiguous record split, merge or variant change")
    offsets = {a.offset: b.offset for a, b in zip(before, after, strict=True)}
    fields = []
    for old, new in zip(before, after, strict=True):
        require(old.kind != "unknown", "cannot relocate unknown records")
        rule = adapter.rules[old.name]
        flow = rule["semantics"]["flow"]
        require(isinstance(flow.get("target", ""), str), "indirect control flow needs project relocation")
        for parameter in rule["operands"]:
            if "target" not in parameter:
                continue
            require(
                old.kind != "text" or "text_span" in old.metadata, "mixed text/address record needs a verified span"
            )
            key = parameter["name"]
            destination = adapter.target(old, key)
            binding = adapter.bindings.get((old.metadata["id"], key))
            mapping: Mapping[int, int] = offsets
            if binding is not None:
                require(destination in binding.before, "missing linked target")
                mapping = binding.offsets if not no_edit else {destination: destination}
            require(destination in mapping, "target is not a known record boundary")
            base = {"file": 0, "instruction": new.offset, "next": new.offset + new.length}[parameter["target"]["base"]]
            size, order, signed = INTEGER_TYPES[parameter["type"]]
            location = new.offset + new.metadata["address_offsets"][key]
            pointer = Pointer(
                location, size, base, signed=signed, big=order == "big", addend=parameter["target"].get("addend", 0)
            )
            fields.append(pointer.field(mapping[destination]))
    return fields


def checked_text_bytes(adapter: AddressReader, token: Token, raw: bytes, current: Token | None) -> bytes:
    """Only verified address slots can vary in an otherwise byte-exact encoded message."""
    if not token.metadata.get("address_offsets"):
        return raw
    if current is None or current.name != token.name or len(raw) != current.length:
        return raw
    expected = bytearray(raw)
    for field in adapter.rules[token.name]["operands"]:
        if "target" in field:
            start = current.metadata["address_offsets"][field["name"]]
            stop = start + INTEGER_TYPES[field["type"]][0]
            expected[start:stop] = current.raw[start:stop]
    return bytes(expected)


def verify_fields(
    adapter: AddressReader, before: Sequence[Token], after: Sequence[Token], *, no_edit: bool = False
) -> None:
    """Derive allowed changes from the original instructions, never from a proposed fixup."""
    template = b"".join(a.raw if a.kind != "text" else b.raw for a, b in zip(before, after, strict=False))
    fields = direct_fields(adapter, before, after, no_edit=no_edit)
    require(relocate_fields(template, fields) == b"".join(t.raw for t in after), "non-address change or wrong address")
