# SPDX-License-Identifier: GPL-2.0-only
"""Plan byte-addressed edits from known consumer boundaries, then independently audit the result."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .engine_adapter import StructuralFixup, Token
from .io import digest, json_bytes, protect_inputs, publish_directory
from .native import relocate_fields
from .errors import require
from .address_fields import (
    Pointer as Pointer,
    direct_fields,
    migrate_table as migrate_table,
    verify_fields as verify_fields,
)

from .static_adapter import SpecAdapter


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
    output = relocate_fields(candidate, direct_fields(adapter, before, preliminary))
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
