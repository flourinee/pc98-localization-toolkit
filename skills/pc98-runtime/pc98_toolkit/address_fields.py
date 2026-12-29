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


class AddressReader(Protocol):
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
    return relocate_fields(data, fields)


def _shape(tokens: Sequence[Token]) -> list[tuple[str, str]]:
    return [(t.metadata["id"], t.kind) for t in tokens]


def direct_fields(
    adapter: AddressReader, before: Sequence[Token], after: Sequence[Token]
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
            require(old.kind != "text", "mixed text/address record needs project relocation")
            key = parameter["name"]
            destination = adapter.target(old, key)
            require(destination in offsets, "target is not a known record boundary")
            base = {"file": 0, "instruction": new.offset, "next": new.offset + new.length}[parameter["target"]["base"]]
            size, order, signed = INTEGER_TYPES[parameter["type"]]
            location = new.offset + old.metadata["address_offsets"][key]
            pointer = Pointer(
                location, size, base, signed=signed, big=order == "big", addend=parameter["target"].get("addend", 0)
            )
            fields.append(pointer.field(offsets[destination]))
    return fields


def verify_fields(adapter: AddressReader, before: Sequence[Token], after: Sequence[Token]) -> None:
    """Derive allowed changes from the original instructions, never from a proposed fixup."""
    template = b"".join(a.raw if a.kind != "text" else b.raw for a, b in zip(before, after, strict=False))
    fields = direct_fields(adapter, before, after)
    require(relocate_fields(template, fields) == b"".join(t.raw for t in after), "non-address change or wrong address")
