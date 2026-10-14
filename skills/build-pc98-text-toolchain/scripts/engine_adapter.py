#!/usr/bin/env python3
"""Base interface for lossless PC-98 script parser/rebuilder adapters."""

from __future__ import annotations

import argparse
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Mapping


class AdapterError(RuntimeError):
    pass


@dataclass(frozen=True)
class Reference:
    """A consumer-confirmed reference, independent of relocated numeric addresses."""
    record_id: str
    field: str
    target_id: str
    target_part: str = "start"
    unit: str = "byte"
    base: str = "file"


@dataclass(frozen=True)
class StructuralFixup:
    record_id: str
    before: bytes
    after: bytes
    reason: str


@dataclass(frozen=True)
class Token:
    kind: str
    offset: int
    length: int
    raw: bytes
    name: str = ""
    text: str = ""
    codec: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def validate(self, source: bytes) -> None:
        if self.length <= 0:
            raise AdapterError(f"token at 0x{self.offset:X} does not make forward progress")
        if len(self.raw) != self.length:
            raise AdapterError(f"token raw length mismatch at 0x{self.offset:X}")
        if source[self.offset : self.offset + self.length] != self.raw:
            raise AdapterError(f"token bytes disagree with source at 0x{self.offset:X}")


class EngineAdapter(ABC):
    """Implement the three abstract hooks; reuse parse/rebuild validation."""

    adapter_id = "replace-with-engine-adapter-id"

    @abstractmethod
    def decode_next(self, data: bytes, offset: int, state: dict[str, Any]) -> Token:
        """Decode exactly one token using real interpreter precedence."""

    @abstractmethod
    def encode_text(self, text: str, token: Token) -> bytes:
        """Encode translated Unicode and reject parser-reserved collisions."""

    def finalize(self, original: bytes, rebuilt_stream: bytes, tokens: list[Token]) -> bytes:
        """Override to update pointers, lengths, compression, checksums, or containers."""
        return rebuilt_stream

    def parse(self, data: bytes) -> list[Token]:
        tokens: list[Token] = []
        state: dict[str, Any] = {}
        cursor = 0
        while cursor < len(data):
            token = self.decode_next(data, cursor, state)
            if token.offset != cursor:
                raise AdapterError(
                    f"coverage gap: expected token at 0x{cursor:X}, got 0x{token.offset:X}"
                )
            token.validate(data)
            tokens.append(token)
            cursor += token.length
        if cursor != len(data):
            raise AdapterError(f"parser ended at 0x{cursor:X}, file size is 0x{len(data):X}")
        return tokens

    def rebuild(self, original: bytes, translations: Mapping[int, str]) -> bytes:
        tokens = self.parse(original)
        output = bytearray()
        for token in tokens:
            translation = translations.get(token.offset, "")
            if token.kind == "text" and translation:
                output.extend(self.encode_text(translation, token))
            else:
                output.extend(token.raw)
        return self.finalize(original, bytes(output), tokens)

    def control_signature(self, data: bytes) -> list[tuple[str, str, bytes]]:
        return [
            (token.kind, token.name, token.raw)
            for token in self.parse(data)
            if token.kind != "text"
        ]

    def references(self, data: bytes) -> list[Reference]:
        """Override for every indexed/aliased consumer, using stable semantic targets."""
        return []

    def validate_fixup(self, original: bytes, rebuilt: bytes, before: Token,
                       after: Token, fixup: StructuralFixup) -> None:
        """Prove address/length/checksum corrections from inputs; never a blanket allow."""
        raise AdapterError("structural fixups require an engine-specific validator")

    def verify_rebuild(self, original: bytes, rebuilt: bytes, *, no_edit: bool = False,
                       fixups: tuple[StructuralFixup, ...] = ()) -> None:
        if no_edit and original != rebuilt:
            raise AdapterError("no-edit rebuild is not byte-identical")
        left = [t for t in self.parse(original) if t.kind != "text"]
        right = [t for t in self.parse(rebuilt) if t.kind != "text"]
        if len(left) != len(right):
            raise AdapterError("control token count changed")
        declarations = {f.record_id: f for f in fixups}
        if len(declarations) != len(fixups) or any(not f.record_id or not f.reason for f in fixups):
            raise AdapterError("duplicate/incomplete fixup declaration")
        used = set()
        for before, after in zip(left, right):
            if (before.kind, before.name) != (after.kind, after.name):
                raise AdapterError("control token kind/order changed")
            identity = before.metadata.get("id")
            if identity != after.metadata.get("id"):
                raise AdapterError("control record identity changed")
            if before.raw == after.raw:
                continue
            if before.kind == "unknown":
                raise AdapterError("unknown records must remain byte-identical")
            fixup = declarations.get(identity)
            if fixup is None or identity in used or (fixup.before, fixup.after) != (before.raw, after.raw):
                raise AdapterError("undeclared or mismatched structural change")
            self.validate_fixup(original, rebuilt, before, after, fixup)
            used.add(identity)
        if used != set(declarations):
            raise AdapterError("unused fixup declaration")
        old_refs, new_refs = self.references(original), self.references(rebuilt)
        for refs in (old_refs, new_refs):
            if len({(r.record_id, r.field) for r in refs}) != len(refs):
                raise AdapterError("duplicate semantic reference identity")
            if any(not r.target_id or not r.record_id or not r.field for r in refs):
                raise AdapterError("incomplete semantic reference")
        if {(r.record_id, r.field): r for r in old_refs} != {(r.record_id, r.field): r for r in new_refs}:
            raise AdapterError("reference no longer reaches the same semantic target")


class DemoAdapter(EngineAdapter):
    """Tiny deterministic adapter used only by the built-in self-test."""

    adapter_id = "demo-ascii-v1"

    def decode_next(self, data: bytes, offset: int, state: dict[str, Any]) -> Token:
        value = data[offset]
        if value == 0:
            return Token("control", offset, 1, data[offset : offset + 1], name="end")
        return Token("text", offset, 1, data[offset : offset + 1], text=chr(value), codec="ascii")

    def encode_text(self, text: str, token: Token) -> bytes:
        encoded = text.encode("ascii")
        if b"\x00" in encoded:
            raise AdapterError("NUL collides with demo end control")
        return encoded


def self_test() -> None:
    adapter = DemoAdapter()
    original = b"AB\x00"
    assert adapter.parse(original)[-1].name == "end"
    rebuilt = adapter.rebuild(original, {0: "XY"})
    assert rebuilt == b"XYB\x00"
    adapter.verify_rebuild(original, adapter.rebuild(original, {}), no_edit=True)
    try:
        adapter.rebuild(original, {0: "\x00"})
    except AdapterError:
        pass
    else:
        raise AssertionError("collision self-test did not fail")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("self-test",))
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
        print("engine_adapter_self_test=ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
