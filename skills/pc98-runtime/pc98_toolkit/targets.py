# SPDX-License-Identifier: GPL-2.0-only
"""Compile a single table of reviewed translations for multiple proven consumers."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from .io import digest, json_bytes, protect_inputs, publish as publish, read_json
from .relocation import relocate
from .static_adapter import SpecAdapter
from .static_op_spec import load_spec
from .errors import require


def build_targets(plan: Path, output: Path) -> dict[str, Any]:
    config = read_json(plan)
    keys = config["targets"]
    require(
        isinstance(keys, dict) and bool(keys) and len({k.casefold() for k in keys}) == len(keys),
        "duplicate/empty targets",
    )
    paths = [plan, plan.parent / config["translations"]]
    translations = read_json(paths[1])
    require(
        isinstance(translations, dict) and all(isinstance(s, str) and s for s in translations.values()),
        "expected reviewed strings by source ID",
    )
    reports: dict[str, Any] = {}
    artifacts = {}
    for key, target in keys.items():
        require(re.fullmatch("[A-Za-z0-9_-]+", key) is not None, "unsafe target name")
        spec = load_spec(plan.parent / target["spec"])
        source = plan.parent / target["source"]
        paths.extend([source, *(Path(i["path"]) for i in spec.inputs)])
        raw = source.read_bytes()
        require(digest(raw) == target["sha256"], f"{key} source identity mismatch")
        adapter = SpecAdapter(spec, target["stream"])
        ids = {t.metadata["id"]: t.offset for t in adapter.parse(raw) if t.kind == "text"}
        names = target.get("records", {k: k for k in translations})
        require(
            names.keys() == translations.keys()
            and set(names.values()) <= ids.keys()
            and len(set(names.values())) == len(names),
            "incomplete or duplicate target mapping",
        )
        result, report = relocate(adapter, raw, {ids[names[k]]: s for k, s in translations.items()})
        require(len(result) <= target["capacity"], f"{key} capacity exceeded")
        artifacts[key + "/stream.bin"] = result
        artifacts[key + "/relocation.json"] = json_bytes(report)
        reports[key] = {
            "bytes": len(result),
            "sha256": digest(result),
            "adapter": adapter.adapter_id,
            "source_sha256": digest(raw),
            "map_sha256": digest(artifacts[key + "/relocation.json"]),
        }
    protect_inputs(output, paths)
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
