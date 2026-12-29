# SPDX-License-Identifier: GPL-2.0-only
"""Plan byte-addressed edits from known consumer boundaries, then independently audit the result."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .engine_adapter import StructuralFixup, Token
from .io import digest, json_bytes, protect_inputs, publish_directory
from .native import relocate_fields
from .static_op_spec import INTEGER_TYPES, require

from .static_adapter import SpecAdapter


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


def _fields(
    adapter: SpecAdapter, before: Sequence[Token], after: Sequence[Token]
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


def verify_fields(adapter: SpecAdapter, before: Sequence[Token], after: Sequence[Token]) -> None:
    """Derive allowed changes from the original instructions, never from a proposed fixup."""
    template = b"".join(a.raw if a.kind != "text" else b.raw for a, b in zip(before, after, strict=False))
    fields = _fields(adapter, before, after)
    require(relocate_fields(template, fields) == b"".join(t.raw for t in after), "non-address change or wrong address")


def relocate(adapter: SpecAdapter, data: bytes, edits: Mapping[int, str]) -> tuple[bytes, dict[str, Any]]:
    direct = _direct(adapter)
    return _relocate(direct, data, edits, direct.parse(data))


def _direct(adapter: SpecAdapter) -> SpecAdapter:
    require(adapter.spec.semantics_complete, "incomplete semantics")
    return SpecAdapter(adapter.spec, adapter.stream_id, direct_relocation=True)


def relocate_by_id(adapter: SpecAdapter, data: bytes, translations: Mapping[str, str]) -> tuple[bytes, dict[str, Any]]:
    """Resolve text IDs against the exact records subsequently used by the rebuilder and OP audit."""
    direct = _direct(adapter)
    before = direct.parse(data)
    ids = {token.metadata["id"]: token.offset for token in before if token.kind == "text"}
    require(translations.keys() <= ids.keys() and all(isinstance(s, str) and s for s in translations.values()),
            "invalid translations or record IDs in target mapping")
    edits = {ids[name]: value for name, value in translations.items()}
    return _relocate(direct, data, edits, before)


def _relocate(adapter: SpecAdapter, data: bytes, edits: Mapping[int, str],
              before: list[Token]) -> tuple[bytes, dict[str, Any]]:
    candidate = adapter.rebuild(data, edits, tokens=before)
    preliminary = adapter.parse(candidate)
    output = relocate_fields(candidate, _fields(adapter, before, preliminary))
    after = adapter.parse(output)
    pairs = list(zip(before, after, strict=True))
    changes = tuple(
        StructuralFixup(a.metadata["id"], a.raw, b.raw, "direct-address")
        for a, b in pairs
        if a.kind != "text" and a.raw != b.raw
    )
    audit = adapter.audit_rebuild(data, output, edits, fixups=changes, source_tokens=before)
    require(audit["ok"], f"invalid rebuilt stream: {audit['problems']}")
    return output, {
        "format": "pc98-relocation-v1",
        "source_sha256": digest(data),
        "output_sha256": digest(output),
        "relocation": "direct-v1",
        "file": adapter.stream_id,
        "adapter_id": adapter.adapter_id,
        "op_spec_sha256": adapter.spec.inputs[0]["sha256"],
        "records": [
            {
                "id": a.metadata["id"],
                "before": a.offset,
                "after": b.offset,
                "before_end": a.offset + a.length,
                "after_end": b.offset + b.length,
            }
            for a, b in pairs
        ],
        "fixups": {
            adapter.stream_id: [
                {"record_id": c.record_id, "before_hex": c.before.hex(), "after_hex": c.after.hex(), "reason": c.reason}
                for c in changes
            ]
        },
        "audit": audit,
    }


def rebuild_directory(
    adapter: SpecAdapter, data: bytes, edits: Path, output: Path, inputs: list[dict[str, Any]]
) -> dict[str, Any]:
    protect_inputs(output, [edits, *(i["path"] for i in inputs)])
    raw = edits.read_bytes()
    request = json.loads(raw)
    require(isinstance(request, dict) and request.get("source_sha256") == digest(data), "stale source")
    changes = request.get("translations")
    require(isinstance(changes, dict), "invalid translations or record IDs")
    result, report = relocate_by_id(adapter, data, changes)
    report.update(ok=True, edits_sha256=digest(raw), inputs=inputs)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / "stage"
        stage.mkdir()
        (stage / "stream.bin").write_bytes(result)
        (stage / "relocation.json").write_bytes(json_bytes(report))
        publish_directory(stage, output)
    return report
