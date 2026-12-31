# SPDX-License-Identifier: GPL-2.0-only
"""Compile one canonical master into whole, jointly audited page sets."""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from importlib.util import cache_from_source
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from . import audit_ops, static_interpreter
from . import text_manifest as tm
from .contracts import TextManifest
from .errors import require
from .font_codec import load_map
from .io import digest, fingerprint, json_bytes, protect_inputs, publish_directory, read_json, sha256_file, source_path
from .relocation import relocate_pages
from .static_adapter import SpecAdapter
from .static_op_spec import load_spec


@dataclass
class _Build:
    master: Path
    source: Path
    overrides: list[Path]
    font: Path | None
    adapter: SpecAdapter
    links: dict[str, str]
    files: dict[str, bytes]
    maps: dict[str, dict[str, Any]]
    subset: TextManifest | None
    sizes: dict[str, int]
    omitted: dict[str, str]


def _compile(plan: Path, config: dict[str, Any], output: Path | None = None) -> dict[str, _Build]:
    root = plan.parent
    require(config.keys() <= {"manifest", "source_root", "overrides", "targets"}, "unknown or ambiguous manifest plan")
    master = root / config["manifest"]
    source = root / config["source_root"]
    data = tm.load(master, source)
    inputs = [master, plan]
    files = {entry["file"]: source_path(source, entry["file"]) for entry in data["files"]}
    inputs.extend(files.values())
    targets = config["targets"]
    require(
        isinstance(targets, dict) and bool(targets) and len({k.casefold() for k in targets}) == len(targets),
        "duplicate/empty targets",
    )
    result = {}
    for key, target in targets.items():
        require(re.fullmatch("[A-Za-z0-9_-]+", key) is not None, "unsafe target name")
        require(
            target.keys() <= {"spec", "capacities", "links", "font_map", "omit_files", "overrides"},
            "unknown target option",
        )
        sizes = target["capacities"]
        omit = target.get("omit_files", {})
        require(
            isinstance(sizes, dict)
            and bool(sizes)
            and isinstance(omit, dict)
            and all(type(v) is int and v >= 0 for v in sizes.values())
            and all(isinstance(v, str) and v.strip() for v in omit.values())
            and sizes.keys().isdisjoint(omit)
            and sizes.keys() | omit.keys() == files.keys(),
            "invalid file coverage, capacity or omission reason",
        )
        layers = [config.get("overrides", []), target.get("overrides", [])]
        require(all(isinstance(layer, list) for layer in layers), "expected ordered override layers")
        overrides = [root / item for layer in layers for item in layer]
        inputs.extend(overrides)
        effective = audit_ops.effective_projection(data, overrides)
        translations = {r["id"]: r["text"] for r in effective if r["file"] in sizes and r["text"]}
        spec = load_spec(root / target["spec"])
        inputs.extend(Path(i["path"]) for i in spec.inputs)
        font = root / target["font_map"] if "font_map" in target else None
        if font:
            inputs.append(font)
        adapter = SpecAdapter(spec, font_map=load_map(font) if font else None)
        require(adapter.adapter_id == data["adapter_id"], "manifest adapter mismatch")
        originals = {name: files[name].read_bytes() for name in sizes}
        links = target.get("links", {})
        require(isinstance(links, dict) and all(isinstance(v, str) for v in links.values()), "invalid page links")
        rebuilt, reports = relocate_pages(adapter, originals, translations, links)
        subset = None
        if omit:
            # The projected master is explicitly scoped. It cannot certify excluded pages.
            subset = tm.validate({**data, "files": [deepcopy(e) for e in data["files"] if e["file"] in sizes]})
            for _, row in tm.text_records(subset):
                if row["scope"] == "editable":
                    row["translation_final"] = translations.get(row["id"], "")
        result[key] = _Build(master, source, overrides, font, adapter, links, rebuilt, reports, subset, sizes, omit)
    if output:
        protect_inputs(output, inputs)
        require(not output.resolve().is_relative_to(source.resolve()), "output inside original streams")
    return result


def impact(plan: Path, config: dict[str, Any], baseline: Path, prior: dict[str, Any]) -> dict[str, Any]:
    details = {}
    for key, item in _compile(plan, config).items():
        changed = []
        for name, data in item.files.items():
            try:
                previous = source_path(baseline, key + "/streams/" + name).read_bytes()
            except (ValueError, OSError):
                previous = None
            if previous != data:
                changed.append(name)
        over = [name for name, data in item.files.items() if len(data) > item.sizes[name]]
        details[key] = {
            "action": "rebuild",
            "scope": "full-target",
            "changed_files": changed,
            "reason": "capacity-exceeded" if over else "joint-page-audit",
            "over_capacity": over,
            "checks": ["all"],
        }
    return {
        "format": "pc98-target-impact-v1",
        "targets": details,
        "ok": not any(v["over_capacity"] for v in details.values()),
        "removed_targets": sorted(prior.keys() - details.keys()),
        "rebuild": list(details),
        "reuse": [],
    }


def _stage(item: _Build, folder: Path, final: Path) -> dict[str, Any]:
    # Use a sibling staging tree of the same depth so generated relative bindings stay valid.
    spec = item.adapter.spec
    bundle = folder / "interpreter"
    static_interpreter.build(spec.path, bundle, expected_sha256=spec.inputs[0]["sha256"])
    profile = read_json(bundle / "op-profile.json")
    profile.update(relocation="direct-v1", links=item.links, fixups={k: r["fixups"][k] for k, r in item.maps.items()})
    if item.font:
        profile["font_map"] = {"path": static_interpreter.relative(item.font, bundle), "sha256": sha256_file(item.font)}
    profile_path = bundle / "linked-profile.json"
    profile_path.write_bytes(json_bytes(profile))
    master, overrides = item.master, item.overrides
    if item.subset:
        master = folder / "text.json"
        master.write_bytes(json_bytes(item.subset))
        overrides = []
    streams = folder / "streams"
    summaries = {}
    for name, data in item.files.items():
        require(len(data) <= item.sizes[name], f"{name} capacity exceeded")
        stream = streams / name
        table = folder / "maps" / (name + ".json")
        for path in (stream, table):
            path.parent.mkdir(parents=True, exist_ok=True)
        stream.write_bytes(data)
        table.write_bytes(json_bytes(item.maps[name]))
        summaries[name] = {"bytes": len(data), "sha256": digest(data), "map_sha256": sha256_file(table)}
    audit = audit_ops.audit(master, item.source, streams, profile_path, overrides)
    cache = Path(cache_from_source(str(bundle / "adapter.py")))
    cache.unlink(missing_ok=True)
    if cache.parent.is_dir():
        cache.parent.rmdir()
    require(audit["ok"], f"failed OP readback: {[f['problems'] for f in audit['files'] if not f['ok']]}")
    for record in audit["inputs"]:
        path = Path(record["path"])
        if path.is_relative_to(folder):
            record["path"] = str(final / path.relative_to(folder))
    payload = json_bytes(audit)
    (folder / "op-audit.json").write_bytes(payload)
    return {
        "files": summaries,
        "op_audit_sha256": digest(payload),
        "omitted": item.omitted,
        "overrides": [sha256_file(o) for o in item.overrides],
        "adapter": item.adapter.adapter_id,
    }


def build(plan: Path, config: dict[str, Any], output: Path) -> dict[str, Any]:
    builds = _compile(plan, config, output)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)
        reports = {key: _stage(item, stage / key, output / key) for key, item in builds.items()}
        summary = {
            "format": "pc98-targets-v1",
            "ok": True,
            "plan_sha256": fingerprint(config),
            "manifest_sha256": sha256_file(plan.parent / config["manifest"]),
            "targets": reports,
        }
        (stage / "targets.json").write_bytes(json_bytes(summary))
        publish_directory(stage, output)
    return summary
