#!/usr/bin/env python3
"""Base interface for lossless PC-98 script parser/rebuilder adapters."""

from __future__ import annotations

import argparse
import hashlib
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .errors import AdapterError as AdapterError
from .io import digest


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


def _validate_layout(data: bytes, tokens: Sequence[Token]) -> None:
    """Bind reused parser output to every byte, including unknown and control spans."""
    cursor = 0
    for token in tokens:
        if token.offset != cursor:
            raise AdapterError(f"token coverage gap or overlap at 0x{cursor:X}")
        Token.validate(token, data)
        cursor += token.length
    if cursor != len(data):
        raise AdapterError(f"token coverage ended at 0x{cursor:X}, expected 0x{len(data):X}")


def verify_packed_readback(
    packed: bytes,
    expected: Sequence[bytes],
    *,
    decode: Callable[[bytes], Iterable[bytes]],
    engine_decode: Callable[[bytes], Iterable[bytes]] | None = None,
) -> dict[str, str | int | bool]:
    """Check ordered consumer units from the actual packed buffer, without logging payloads.

    The project supplies the independent expected units and decoders. Enabling execution
    and establishing native provenance are the caller's responsibility.
    """
    units = tuple(expected)
    if not isinstance(packed, bytes) or not packed or not units:
        raise AdapterError("packed bytes and a nonempty consumer sequence are required")
    if engine_decode is decode:
        raise AdapterError("engine readback requires a separate decoder")
    fingerprint = hashlib.sha256()
    for unit in units:
        if not isinstance(unit, bytes):
            raise AdapterError("expected consumer units must be bytes")
        fingerprint.update(len(unit).to_bytes(8, "little"))
        fingerprint.update(unit)
    readers = [("adapter", decode)]
    if engine_decode is not None:
        readers.append(("engine", engine_decode))
    for label, reader in readers:
        result = iter(reader(packed))
        for i, wanted in enumerate(units):
            got = next(result, None)
            if not isinstance(got, bytes) or got != wanted:
                raise AdapterError(f"{label} readback differs at consumer unit {i}")
        if any(True for _ in result):
            raise AdapterError(f"{label} readback contains extra consumer units")
    return {
        "packed_sha256": digest(packed),
        "consumer_sha256": fingerprint.hexdigest(),
        "consumer_units": len(units),
        "consumer_bytes": sum(map(len, units)),
        "engine_checked": engine_decode is not None,
    }


class EngineAdapter(ABC):
    """Decode valid progress tokens and encode bytes; explicit audits prove fidelity."""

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
                raise AdapterError(f"coverage gap: expected token at 0x{cursor:X}, got 0x{token.offset:X}")
            token.validate(data)
            tokens.append(token)
            cursor += token.length
        if cursor != len(data):
            raise AdapterError(f"parser ended at 0x{cursor:X}, file size is 0x{len(data):X}")
        return tokens

    def parse_output(self, data: bytes) -> list[Token]:
        """Source and target codecs coincide unless an adapter explicitly separates them."""
        return self.parse(data)

    def audited_text_bytes(self, token: Token, raw: bytes, current: Token | None) -> bytes:
        return raw

    def rebuild(self, original: bytes, translations: Mapping[int, str], *, tokens: list[Token] | None = None) -> bytes:
        if tokens is None:
            tokens = self.parse(original)
        else:
            _validate_layout(original, tokens)
        if translations and not translations.keys() <= {t.offset for t in tokens if t.kind == "text"}:
            raise AdapterError("invalid rebuilt stream: translation keys must identify original text tokens")
        output = bytearray()
        for token in tokens:
            translation = translations.get(token.offset, "")
            if token.kind == "text" and translation:
                output.extend(self.encode_text(translation, token))
            else:
                output.extend(token.raw)
        return self.finalize(original, bytes(output), tokens)

    def control_signature(self, data: bytes) -> list[tuple[str, str, bytes]]:
        return [(token.kind, token.name, token.raw) for token in self.parse(data) if token.kind != "text"]

    def references(
        self, data: bytes, *, tokens: Sequence[Token] | None = None, rebuilt: bool = False
    ) -> list[Reference]:
        """Override for every indexed/aliased consumer, using stable semantic targets."""
        return []

    def reference_target_ids(self, data: bytes, *, tokens: Sequence[Token] | None = None) -> set[str]:
        """Override for external targets only with hash-bound consumer evidence."""
        tokens = self.parse(data) if tokens is None else tokens
        return {token.metadata["id"] for token in tokens if isinstance(token.metadata.get("id"), str)}

    def validate_fixup(
        self, original: bytes, rebuilt: bytes, before: Token, after: Token, fixup: StructuralFixup
    ) -> None:
        """Prove address/length/checksum corrections from inputs; never a blanket allow."""
        raise AdapterError("structural fixups require an engine-specific validator")

    def _verify_references(
        self,
        original: bytes,
        rebuilt: bytes,
        source_tokens: Sequence[Token],
        target_tokens: Sequence[Token],
        *,
        no_edit: bool,
    ) -> None:
        old_refs = self.references(original, tokens=source_tokens, rebuilt=False)
        new_refs = self.references(rebuilt, tokens=target_tokens, rebuilt=not no_edit)
        for stream, refs, tokens in ((original, old_refs, source_tokens), (rebuilt, new_refs, target_tokens)):
            if len({(r.record_id, r.field) for r in refs}) != len(refs):
                raise AdapterError("duplicate semantic reference identity")
            if any(not r.target_id or not r.record_id or not r.field for r in refs):
                raise AdapterError("incomplete semantic reference")
            targets = self.reference_target_ids(stream, tokens=tokens) if refs else set()
            if any(r.target_id not in targets for r in refs):
                raise AdapterError("reference target has no validated record identity")
        if {(r.record_id, r.field): r for r in old_refs} != {(r.record_id, r.field): r for r in new_refs}:
            raise AdapterError("reference no longer reaches the same semantic target")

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
        if no_edit and original != rebuilt:
            raise AdapterError("no-edit rebuild is not byte-identical")
        source_tokens = self.parse(original) if source_tokens is None else source_tokens
        target_tokens = self.parse(rebuilt) if target_tokens is None else target_tokens
        _validate_layout(original, source_tokens)
        _validate_layout(rebuilt, target_tokens)
        left = [t for t in source_tokens if t.kind != "text"]
        right = [t for t in target_tokens if t.kind != "text"]
        if len(left) != len(right):
            raise AdapterError("control token count changed")
        declarations = {f.record_id: f for f in fixups}
        if len(declarations) != len(fixups) or any(not f.record_id or not f.reason for f in fixups):
            raise AdapterError("duplicate/incomplete fixup declaration")
        used = set()
        for before, after in zip(left, right, strict=True):
            if (before.kind, before.name) != (after.kind, after.name):
                raise AdapterError("control token kind/order changed")
            identity = before.metadata.get("id")
            if identity != after.metadata.get("id"):
                raise AdapterError("control record identity changed")
            if before.metadata.get("opcode") != after.metadata.get("opcode"):
                raise AdapterError("control opcode/variant changed")
            if before.raw == after.raw:
                if dict(before.metadata) != dict(after.metadata):
                    raise AdapterError("control operands/semantics changed with identical raw bytes")
                continue
            if before.kind == "unknown":
                raise AdapterError("unknown records must remain byte-identical")
            fixup = declarations.get(identity) if identity is not None else None
            if fixup is None or identity in used or (fixup.before, fixup.after) != (before.raw, after.raw):
                raise AdapterError("undeclared or mismatched structural change")
            self.validate_fixup(original, rebuilt, before, after, fixup)
            used.add(identity)
        if used != set(declarations):
            raise AdapterError("unused fixup declaration")
        self._verify_references(original, rebuilt, source_tokens, target_tokens, no_edit=no_edit)

    def protected_text_controls(self, text: str, token: Token) -> tuple[str, ...]:
        """Retain literal C0/DEL controls; override to include proved inline op syntax."""
        return tuple(char for char in text if ord(char) < 32 or ord(char) == 127)

    def _expected_runs(
        self,
        source_tokens: Sequence[Token],
        target_tokens: Sequence[Token],
        translations: Mapping[int, str],
        fixups: tuple[StructuralFixup, ...],
    ) -> tuple[list[dict[str, Any]], int, dict[str, Any] | None]:
        declarations = {item.record_id: item for item in fixups}
        by_offset = {t.offset: t for t in target_tokens}
        runs: list[dict[str, Any]] = []
        cursor = 0
        for token in source_tokens:
            try:
                text = translations.get(token.offset, "") or token.text
                if token.kind == "text":
                    if self.protected_text_controls(token.text, token) != self.protected_text_controls(text, token):
                        raise AdapterError("inline control sequence differs from source")
                    raw = self.encode_text(text, token) if translations.get(token.offset) else token.raw
                    raw = self.audited_text_bytes(token, raw, by_offset.get(cursor))
                    if not raw:
                        raise AdapterError("text encoder must return nonempty bytes")
                else:
                    identity = token.metadata.get("id")
                    fixup = declarations.get(identity) if identity is not None else None
                    raw = fixup.after if fixup else token.raw
                if token.kind == "text" and runs and runs[-1]["kind"] == "text":
                    runs[-1]["raw"] += raw
                    runs[-1]["text"] += text
                    runs[-1]["length"] += len(raw)
                    runs[-1]["source_offsets"].append(token.offset)
                else:
                    runs.append(
                        {
                            "kind": token.kind,
                            "offset": cursor,
                            "length": len(raw),
                            "raw": raw,
                            "text": text if token.kind == "text" else "",
                            "source_offsets": [token.offset],
                        }
                    )
                cursor += len(raw)
            except (AdapterError, UnicodeError) as error:
                return [], 0, {"check": "encoded_text", "source_offset": token.offset, "error": str(error)}
        return runs, cursor, None

    def _check_run_boundaries(
        self, runs: Sequence[dict[str, Any]], target_tokens: Sequence[Token], errors: list[dict[str, Any]]
    ) -> None:
        index = 0
        for run in runs:
            start, stop = run["offset"], run["offset"] + run["length"]
            observed = []
            while index < len(target_tokens) and target_tokens[index].offset < stop:
                observed.append(target_tokens[index])
                index += 1
            location = {"check": "encoded_text", "source_offsets": run["source_offsets"], "rebuilt_offset": start}
            if not observed or observed[0].offset != start or observed[-1].offset + observed[-1].length != stop:
                errors.append({**location, "error": "parser crossed an intended text/control boundary"})
                continue
            if run["kind"] == "text":
                if any(token.kind != "text" for token in observed):
                    errors.append(
                        {
                            **location,
                            "error": "encoded text was interpreted as an OP or other non-text record",
                            "parsed_kinds": [token.kind for token in observed],
                        }
                    )
                elif b"".join(token.raw for token in observed) != run["raw"]:
                    errors.append(
                        {**location, "error": "final encoded text bytes differ from the selected translation/encoder"}
                    )
                elif "".join(token.text for token in observed) != run["text"]:
                    errors.append({**location, "error": "encoded text decodes differently under the actual parser"})
            elif len(observed) != 1 or observed[0].kind != run["kind"]:
                errors.append({**location, "error": "original non-text record lost its intended boundary"})

    def audit_rebuild(
        self,
        original: bytes,
        rebuilt: bytes,
        translations: Mapping[int, str],
        *,
        fixups: tuple[StructuralFixup, ...] = (),
        source_tokens: list[Token] | None = None,
        target_tokens: list[Token] | None = None,
    ) -> dict[str, Any]:
        """Verify actual text consumption and the complete original control sequence."""
        errors: list[dict[str, Any]] = []
        checks = {"encoded_text": False, "controls": False, "no_edit_roundtrip": False}
        try:
            source_tokens = self.parse(original) if source_tokens is None else source_tokens
            target_tokens = self.parse_output(rebuilt) if target_tokens is None else target_tokens
            _validate_layout(original, source_tokens)
            _validate_layout(rebuilt, target_tokens)
        except (AdapterError, UnicodeError) as error:
            return {"ok": False, "checks": checks, "problems": [{"check": "parse", "error": str(error)}]}

        try:
            no_edit = self.rebuild(original, {}, tokens=source_tokens)
            self.verify_rebuild(
                original, no_edit, no_edit=True, source_tokens=source_tokens, target_tokens=self.parse(no_edit)
            )
            checks["no_edit_roundtrip"] = True
        except (AdapterError, UnicodeError) as error:
            errors.append({"check": "no_edit_roundtrip", "error": str(error)})
        try:
            self.verify_rebuild(
                original, rebuilt, fixups=fixups, source_tokens=source_tokens, target_tokens=target_tokens
            )
            checks["controls"] = True
        except (AdapterError, UnicodeError) as error:
            errors.append({"check": "controls", "error": str(error)})
        text_offsets = {token.offset for token in source_tokens if token.kind == "text"}
        if any(offset not in text_offsets for offset in translations):
            errors.append({"check": "encoded_text", "error": "translation keys must identify original text tokens"})
            return {"ok": False, "checks": checks, "problems": errors}
        runs, cursor, run_error = self._expected_runs(source_tokens, target_tokens, translations, fixups)
        if run_error is not None:
            errors.append(run_error)
            return {"ok": False, "checks": checks, "problems": errors}
        if cursor != len(rebuilt):
            errors.append(
                {
                    "check": "encoded_text",
                    "error": "rebuilt size differs from encoded record/fixup layout",
                    "expected": cursor,
                    "actual": len(rebuilt),
                }
            )
        self._check_run_boundaries(runs, target_tokens, errors)
        checks["encoded_text"] = not any(item["check"] == "encoded_text" for item in errors)
        return {
            "ok": all(checks.values()),
            "checks": checks,
            "problems": errors,
            "source_controls": sum(token.kind != "text" for token in source_tokens),
            "rebuilt_controls": sum(token.kind != "text" for token in target_tokens),
            "source_text_records": len(text_offsets),
            "text_runs_checked": sum(run["kind"] == "text" for run in runs),
            "structural_fixups": [item.record_id for item in fixups],
        }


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
    parser.parse_args()
    self_test()
    print("engine_adapter_self_test=ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
