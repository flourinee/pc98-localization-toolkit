# SPDX-License-Identifier: GPL-2.0-only
"""Compile reviewed translations for independent consumers, with checked optional reuse."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import require
from .font_codec import load_map
from .io import atomic_json, digest, fingerprint, json_bytes, protect_inputs, read_json, sha256_file, source_path
from .io import publish as publish
from .relocation import inspect_baseline, relocate_by_id
from .static_adapter import SpecAdapter
from .static_op_spec import load_spec


@dataclass(frozen=True)
class _Target:
    key: str
    adapter: SpecAdapter
    source: bytes
    translations: dict[str, str]
    capacity: int
    dependencies: dict[str, str]
    records_sha256: str | None
    inputs: list[Path]
    known: bool


def _load(plan: Path, config: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str], list[_Target]]:
    keys = config["targets"]
    require(
        isinstance(keys, dict) and bool(keys) and len({k.casefold() for k in keys}) == len(keys),
        "duplicate/empty targets",
    )
    translations_path = plan.parent / config["translations"]
    translations = read_json(translations_path)
    require(
        isinstance(translations, dict) and all(isinstance(s, str) and s for s in translations.values()),
        "expected reviewed strings by source ID",
    )
    targets = []
    for key, target in keys.items():
        require(re.fullmatch("[A-Za-z0-9_-]+", key) is not None, "unsafe target name")
        spec = load_spec(plan.parent / target["spec"])
        source = plan.parent / target["source"]
        paths = [plan, translations_path, source, *(Path(i["path"]) for i in spec.inputs)]
        raw = source.read_bytes()
        require(digest(raw) == target["sha256"], f"{key} source identity mismatch")
        font = plan.parent / target["font_map"] if "font_map" in target else None
        adapter = SpecAdapter(spec, target["stream"], font_map=load_map(font) if font else None)
        omitted = target.get("omit", {})
        require(
            isinstance(omitted, dict) and all(isinstance(v, str) and v.strip() for v in omitted.values()),
            "explicit reason required for every omitted record",
        )
        names = target.get("records", {k: k for k in translations if k not in omitted})
        require(
            isinstance(names, dict)
            and names.keys().isdisjoint(omitted)
            and names.keys() | omitted.keys() == translations.keys()
            and all(isinstance(name, str) for name in names.values())
            and len(set(names.values())) == len(names),
            "incomplete or duplicate target mapping",
        )
        edits = {name: translations[k] for k, name in names.items()}
        deps = target.get("dependencies", {})
        require(
            isinstance(deps, dict) and all(k and isinstance(v, str) and v for k, v in deps.items()),
            "expected named dependency files",
        )
        paths.extend(plan.parent / p for p in deps.values())
        fingerprints = {k: sha256_file(plan.parent / p) for k, p in deps.items()}
        if font:
            require("font_map" not in deps, "reserved font_map dependency")
            paths.append(font)
            fingerprints["font_map"] = sha256_file(font)
        known = config.keys() <= {"targets", "translations"} and target.keys() <= {
            "spec",
            "source",
            "stream",
            "sha256",
            "capacity",
            "records",
            "dependencies",
            "font_map",
            "omit",
        }
        require(type(target["capacity"]) is int and target["capacity"] >= 0, "invalid capacity")
        mapping_hash = fingerprint(names) if "records" in target or omitted else None
        targets.append(_Target(key, adapter, raw, edits, target["capacity"], fingerprints, mapping_hash, paths, known))
    return config, translations, targets


def _summary(baseline: Path) -> dict[str, Any]:
    try:
        old = read_json(source_path(baseline, "targets.json"))
    except (OSError, ValueError):
        return {}
    if (
        isinstance(old, dict)
        and old.get("format") == "pc98-targets-v1"
        and old.get("ok") is True
        and isinstance(old.get("targets"), dict)
    ):
        return dict(old["targets"])
    return {}


def _assess(
    t: _Target, baseline: Path, previous: dict[str, Any]
) -> tuple[dict[str, Any], tuple[bytes, dict[str, Any]] | None]:
    """Previous files are untrusted. Even consistent hashes must pass the current independent byte audit."""
    item = previous.get(t.key)
    blocked = {"action": "rebuild", "scope": "full-target", "checks": ["all"]}
    if not t.known or not isinstance(item, dict):
        return {**blocked, "reason": "missing-baseline-or-unknown-inputs"}, None
    if item.get("records_sha256") != t.records_sha256:
        return {**blocked, "reason": "record-mapping-change"}, None
    if item.get("dependencies", {}) != t.dependencies:
        return {**blocked, "reason": "dependency-change"}, None
    if item.get("source_sha256") != digest(t.source) or item.get("adapter") != t.adapter.adapter_id:
        return {**blocked, "reason": "source-or-adapter-change"}, None
    try:
        old = source_path(baseline, t.key + "/stream.bin").read_bytes()
        table = source_path(baseline, t.key + "/relocation.json").read_bytes()
        require(
            item.get("bytes") == len(old)
            and item.get("sha256") == digest(old)
            and item.get("map_sha256") == digest(table),
            "damaged baseline",
        )
        report, changed, moved, size = inspect_baseline(t.adapter, t.source, t.translations, old)
        require(json_bytes(report) == table, "unverified baseline map")
    except (OSError, ValueError):
        return {**blocked, "reason": "failed-baseline-readback"}, None
    detail = {
        "changed": changed,
        "moved": moved,
        "old_bytes": len(old),
        "estimated_bytes": size,
        "capacity": t.capacity,
    }
    if size > t.capacity:
        return {**blocked, **detail, "reason": "capacity-exceeded"}, None
    if changed:
        checks = ["script", "layout", "glyphs", "speaker", "voice-context"]
        if moved:
            checks.extend(["addresses", "voice-windows", "music-sites", "save-returns", "guide-locations"])
        return {**detail, "action": "rebuild", "scope": "records", "reason": "text-change", "checks": checks}, None
    return {**detail, "action": "reuse", "scope": "stream", "reason": "verified", "checks": ["readback"]}, (old, report)


def preview_impact(plan: Path, baseline: Path) -> dict[str, Any]:
    """Read-only per-consumer preview. It cannot certify a build or skip required downstream checks."""
    prior = _summary(baseline)
    config = read_json(plan)
    if "manifest" in config:
        from .manifest_targets import impact

        return impact(plan, config, baseline, prior)
    _, _, targets = _load(plan, config)
    decisions = {t.key: _assess(t, baseline, prior)[0] for t in targets}
    return {
        "format": "pc98-target-impact-v1",
        "ok": all(d["reason"] != "capacity-exceeded" for d in decisions.values()),
        "targets": decisions,
        "removed_targets": sorted(prior.keys() - decisions.keys()),
        "rebuild": [k for k, v in decisions.items() if v["action"] == "rebuild"],
        "reuse": [k for k, v in decisions.items() if v["action"] == "reuse"],
    }


def save_impact(plan: Path, baseline: Path, output: Path) -> dict[str, Any]:
    protect_inputs(output, [plan, baseline])
    require(not output.resolve().is_relative_to(baseline.resolve()), "report must be outside baseline")
    result = preview_impact(plan, baseline)
    atomic_json(output, result, overwrite=False)
    return result


def build_targets(plan: Path, output: Path, *, baseline: Path | None = None) -> dict[str, Any]:
    if baseline is not None:
        protect_inputs(output, [baseline])
        require(not output.resolve().is_relative_to(baseline.resolve()), "output must be outside baseline")
    config = read_json(plan)
    if "manifest" in config:
        from .manifest_targets import build

        return build(plan, config, output)
    config, translations, targets = _load(plan, config)
    protect_inputs(output, (path for target in targets for path in target.inputs))
    prior = _summary(baseline) if baseline is not None else {}
    reports: dict[str, Any] = {}
    artifacts = {}
    for t in targets:
        key = t.key
        checked = _assess(t, baseline, prior)[1] if baseline is not None else None
        result, report = checked or relocate_by_id(t.adapter, t.source, t.translations)
        require(len(result) <= t.capacity, f"{key} capacity exceeded")
        artifacts[key + "/stream.bin"] = result
        artifacts[key + "/relocation.json"] = json_bytes(report)
        reports[key] = {
            "bytes": len(result),
            "sha256": digest(result),
            "adapter": t.adapter.adapter_id,
            "source_sha256": digest(t.source),
            "map_sha256": digest(artifacts[key + "/relocation.json"]),
        }
        if t.records_sha256 is not None:
            reports[key]["records_sha256"] = t.records_sha256
        if t.dependencies:
            reports[key]["dependencies"] = t.dependencies
    summary = {
        "format": "pc98-targets-v1",
        "targets": reports,
        "translations_sha256": digest(json_bytes(translations)),
        "plan_sha256": digest(json_bytes(config)),
        "ok": True,
    }
    artifacts["targets.json"] = json_bytes(summary)
    publish(output, artifacts)
    return summary
