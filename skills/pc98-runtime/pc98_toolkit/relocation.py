# SPDX-License-Identifier: GPL-2.0-only
"""Plan byte-addressed edits from known consumer boundaries, then independently audit the result."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .address_fields import (
    Pointer as Pointer,
)
from .address_fields import (
    direct_fields,
)
from .address_fields import (
    migrate_table as migrate_table,
)
from .address_fields import (
    verify_fields as verify_fields,
)
from .engine_adapter import StructuralFixup, Token
from .errors import require
from .io import digest, json_bytes, protect_inputs, publish_directory
from .native import relocate_fields
from .page_graph import Pages, bind_pages, read_pages
from .static_adapter import SpecAdapter


def relocate(adapter: SpecAdapter, data: bytes, edits: Mapping[int, str]) -> tuple[bytes, dict[str, Any]]:
    direct = _direct(adapter)
    return _relocate(direct, data, edits, direct.parse(data))


def _direct(adapter: SpecAdapter) -> SpecAdapter:
    require(adapter.spec.semantics_complete, "incomplete semantics")
    require(not adapter.external_links, "cross-page links require a joint page build")
    return adapter.derive(direct_relocation=True)


def relocate_by_id(adapter: SpecAdapter, data: bytes, translations: Mapping[str, str]) -> tuple[bytes, dict[str, Any]]:
    """Resolve text IDs against the exact records subsequently used by the rebuilder and OP audit."""
    direct, before, edits = _prepare(adapter, data, translations)
    return _relocate(direct, data, edits, before)


def _prepare(
    adapter: SpecAdapter, data: bytes, translations: Mapping[str, str]
) -> tuple[SpecAdapter, list[Token], dict[int, str]]:
    direct = _direct(adapter)
    before = direct.parse(data)
    ids = {token.metadata["id"]: token.offset for token in before if token.kind == "text"}
    require(
        translations.keys() <= ids.keys() and all(isinstance(s, str) and s for s in translations.values()),
        "invalid translations or record IDs in target mapping",
    )
    return direct, before, {ids[name]: value for name, value in translations.items()}


def inspect_baseline(
    adapter: SpecAdapter, data: bytes, translations: Mapping[str, str], output: bytes
) -> tuple[dict[str, Any], list[str], list[str], int]:
    """Verify prior bytes and predict edits by encoded record boundaries, never by total size alone."""
    direct, before, edits = _prepare(adapter, data, translations)
    after = direct.parse_output(output)
    verify_fields(direct, before, after)
    changed, moved = [], []
    end = 0
    prior: dict[int, str] = {}
    for original, old in zip(before, after, strict=True):
        start = end
        end += old.length
        if original.kind == "text":
            if old.raw != original.raw:
                prior[original.offset] = old.text
            expected = (
                direct.encode_text(edits[original.offset], original) if original.offset in edits else original.raw
            )
            if old.raw != direct.audited_text_bytes(original, expected, old) or old.text != edits.get(
                original.offset, original.text
            ):
                changed.append(original.metadata["id"])
                end += len(expected) - old.length
        if start != old.offset or end != old.offset + old.length:
            moved.append(original.metadata["id"])
    report = _report(direct, data, prior if changed else edits, before, output, after)
    return report, changed, moved, end


def _candidate(
    adapter: SpecAdapter, data: bytes, edits: Mapping[int, str], before: list[Token]
) -> tuple[bytes, list[Token]]:
    # Until addresses are rewritten, old operands are not trustworthy run boundaries.
    if adapter.text_runs:
        raw = bytearray()
        starts = []
        for token in before:
            starts.append(len(raw))
            text = edits.get(token.offset)
            raw.extend(adapter.encode_text(text, token) if token.kind == "text" and text else token.raw)
        candidate = bytes(raw)
        return candidate, adapter.parse_output(candidate, protected_offsets=starts)
    candidate = adapter.rebuild(data, edits, tokens=before)
    return candidate, adapter.parse_output(candidate)


def relocate_pages(
    adapter: SpecAdapter, sources: Mapping[str, bytes], translations: Mapping[str, str], links: Mapping[str, str]
) -> tuple[dict[str, bytes], dict[str, dict[str, Any]]]:
    """Lay out every page before resolving any field, including cyclic transfers."""
    adapters, before, transfers = read_pages(_direct(adapter), sources, links)
    require(transfers.keys() == links.keys(), "indirect page link needs project relocation")
    edits: dict[str, dict[int, str]] = {name: {} for name in sources}
    records = {
        t.metadata["id"]: (name, t.offset) for name, tokens in before.items() for t in tokens if t.kind == "text"
    }
    for key, text in translations.items():
        require(key in records and isinstance(text, str) and bool(text), "invalid page translation mapping")
        name, offset = records[key]
        edits[name][offset] = text

    candidates: dict[str, bytes] = {}
    layout: Pages = {}
    for name, page in adapters.items():
        candidates[name], layout[name] = _candidate(page, sources[name], edits[name], before[name])
    bind_pages(adapters, before, layout, transfers)
    output = {
        name: relocate_fields(candidates[name], direct_fields(page, before[name], layout[name]))
        for name, page in adapters.items()
    }
    after = {name: page.parse_output(output[name]) for name, page in adapters.items()}
    bind_pages(adapters, before, after, transfers)
    reports = {}
    for name, page in adapters.items():
        report = _report(page, sources[name], edits[name], before[name], output[name], after[name])
        report["links"] = []
        reports[name] = report
    for key, (name, field, dest, old) in transfers.items():
        binding = adapters[name].bindings[key, field]
        reports[name]["links"].append(
            {
                "record_id": key,
                "field": field,
                "page": dest,
                "target_id": binding.before[old].metadata["id"],
                "before": old,
                "after": binding.offsets[old],
                "source_sha256": reports[dest]["source_sha256"],
                "output_sha256": reports[dest]["output_sha256"],
            }
        )
    return output, reports


def _relocate(
    adapter: SpecAdapter, data: bytes, edits: Mapping[int, str], before: list[Token]
) -> tuple[bytes, dict[str, Any]]:
    candidate, preliminary = _candidate(adapter, data, edits, before)
    output = relocate_fields(candidate, direct_fields(adapter, before, preliminary))
    if adapter.protected_offsets:
        moved = {a.offset: b.offset for a, b in zip(before, preliminary, strict=True)}
        adapter.output_offsets = [moved[offset] for offset in adapter.protected_offsets]
    after = adapter.parse_output(output)
    return output, _report(adapter, data, edits, before, output, after)


def _report(
    adapter: SpecAdapter, data: bytes, edits: Mapping[int, str], before: list[Token], output: bytes, after: list[Token]
) -> dict[str, Any]:
    pairs = list(zip(before, after, strict=True))
    changes = tuple(
        StructuralFixup(a.metadata["id"], a.raw, b.raw, "direct-address")
        for a, b in pairs
        if a.kind != "text" and a.raw != b.raw
    )
    audit = adapter.audit_rebuild(data, output, edits, fixups=changes, source_tokens=before)
    require(audit["ok"], f"invalid rebuilt stream: {audit['problems']}")
    return {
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
