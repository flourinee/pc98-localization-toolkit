#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the complete synthetic example using only checkout or explicitly installed skills."""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import subprocess
import sys
from importlib.abc import Loader
from importlib.machinery import ModuleSpec
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    sys.path.insert(0, str(path.parent))
    spec = cast(ModuleSpec, importlib.util.spec_from_file_location(name, path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    cast(Loader, spec.loader).exec_module(module)
    return module


def command(script, *args):
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(script), *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return {"tool": script.name, "exit_code": result.returncode}


def run(output, skills=None):
    output = Path(output).resolve()
    skills = Path(skills or ROOT / "skills").resolve()
    runtime = skills / "pc98-runtime"
    existing = sys.modules.get("pc98_toolkit")
    if existing is not None and Path(cast(str, existing.__file__)).resolve().parent != runtime / "pc98_toolkit":
        raise ValueError("run each selected skill deployment in a fresh interpreter")
    sys.path.insert(0, str(runtime))
    from pc98_toolkit.io import atomic_json as write_json
    from pc98_toolkit.io import read_json
    from pc98_toolkit.io import sha256_file as sha256

    example = ROOT / "examples" / "minimal-project"
    if any(output.is_relative_to(source) or source.is_relative_to(output) for source in (example, skills)):
        raise ValueError("example output must be separate from its inputs")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        previous = output / "example-report.json"
        if not previous.is_file() or read_json(previous).get("synthetic_fixture") is not True:
            raise ValueError("use an empty directory or an existing example output")
    text_scripts = skills / "build-pc98-text-toolchain" / "scripts"
    text = load_module("text_manifest", text_scripts / "text_manifest.py")
    engine = load_module("engine_adapter", text_scripts / "engine_adapter.py")
    fixture = load_module("synthetic_adapter", example / "adapter.py")
    adapter = fixture.SyntheticAdapter()
    original_file = example / "original" / "SCENE.BIN"
    original_hash = sha256(original_file)
    original = original_file.read_bytes()
    roundtrip = adapter.rebuild(original, {})
    adapter.verify_rebuild(original, roundtrip, no_edit=True)
    records = []
    for token in adapter.parse(original):
        record = {
            "id": token.metadata["id"],
            "kind": token.kind,
            "name": token.name,
            "offset": token.offset,
            "length": token.length,
            "raw_hex": token.raw.hex(),
            "metadata": dict(token.metadata),
        }
        if token.kind == "text":
            record.update(
                original_text=token.text, codec=token.codec, scene="synthetic-gate", speaker="guard", byte_limit=100
            )
        records.append(record)
    master = text.create(
        {"adapter_id": adapter.adapter_id, "files": [{"file": "SCENE.BIN", "records": records}]}, example / "original"
    )
    text.atomic_json(output / "text-manifest.initial.json", master)
    text.export_views(master, output / "text.csv", output / "controls.json")
    translations = read_json(example / "translations.json")
    with (output / "text.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns, rows = cast(list[str], reader.fieldnames), list(reader)
    for row in rows:
        row["translation_draft"] = translations[row["id"]]
        row["translation_final"] = translations[row["id"]]
    with (output / "text.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    master = text.import_view(master, output / "text.csv")
    text.atomic_json(output / "text-manifest.json", master)
    reviews = []
    for _, row in text.text_records(master):
        reviews.append(
            {
                "id": row["id"],
                "source_sha256": text.digest(row["original_text"].encode("utf-8")),
                "translation_sha256": text.digest(row["translation_final"].encode("utf-8")),
                "coverage": "full",
                "first_pass_reviewed": True,
                "second_pass_reviewed": True,
                "accuracy": "pass",
                "terminology": "pass",
                "voice": "pass",
                "context_refs": ["synthetic-gate"],
                "pending_actions": [],
                "translation_agent": "static-example-translation-fixture",
                "review_agent": "static-example-review-fixture",
                "synthetic_fixture": True,
            }
        )
    write_json(output / "reviews.json", reviews)
    invocations = []
    translate = skills / "translate-pc98-text" / "scripts"
    invocations.append(
        command(
            translate / "prepare_context.py",
            "--manifest",
            output / "text-manifest.json",
            "--out",
            output / "context.json",
        )
    )
    rebuilt = adapter.rebuild(
        original, {row["offset"]: row["translation_final"] for _, row in text.text_records(master)}
    )
    fixups = (
        ()
        if original[:6] == rebuilt[:6]
        else (engine.StructuralFixup("header", original[:6], rebuilt[:6], "synthetic end-reference relocation"),)
    )
    adapter.verify_rebuild(original, rebuilt, fixups=fixups)
    (output / "SCENE.rebuilt.bin").write_bytes(rebuilt)
    profile = {
        "format": "pc98-op-audit-profile-v1",
        "adapter_id": adapter.adapter_id,
        "encoding": "utf-8",
        "adapter": {"path": str(example / "adapter.py"), "sha256": sha256(example / "adapter.py")},
        "op_spec": {"path": str(example / "README.md"), "sha256": sha256(example / "README.md")},
        "rebuilt_paths": {"SCENE.BIN": "SCENE.rebuilt.bin"},
        "fixups": {
            "SCENE.BIN": [
                {
                    "record_id": item.record_id,
                    "before_hex": item.before.hex(),
                    "after_hex": item.after.hex(),
                    "reason": item.reason,
                }
                for item in fixups
            ]
        },
    }
    write_json(output / "op-profile.json", profile)
    invocations.append(
        command(
            text_scripts / "audit_ops.py",
            "--manifest",
            output / "text-manifest.json",
            "--source-root",
            example / "original",
            "--rebuilt-root",
            output,
            "--profile",
            output / "op-profile.json",
            "--report",
            output / "op-audit.json",
        )
    )
    invocations.append(
        command(
            translate / "audit_translation.py",
            "--manifest",
            output / "text-manifest.json",
            "--terminology",
            example / "terminology.json",
            "--ledger",
            output / "reviews.json",
            "--encoding",
            "utf-8",
            "--op-report",
            output / "op-audit.json",
            "--report",
            output / "translation-audit.json",
        )
    )
    font = skills / "build-pc98-fonts"
    invocations.append(
        command(
            font / "scripts" / "collect_effective_chars.py",
            "--manifest",
            output / "text-manifest.json",
            "--out",
            output / "required-chars.json",
        )
    )
    invocations.append(
        command(
            font / "assets" / "common" / "fontmap_tool.py",
            "build-map",
            "--chars",
            output / "required-chars.json",
            "--profile",
            example / "font-layout.json",
            "--out",
            output / "font-map.json",
        )
    )
    invocations.append(
        command(font / "scripts" / "build_font_interchange.py", "wqy-profile", "--out", output / "font-sources.json")
    )
    invocations.append(
        command(
            font / "scripts" / "build_font_interchange.py",
            "build",
            "--profile",
            output / "font-sources.json",
            "--map",
            output / "font-map.json",
            "--out-dir",
            output / "glyphs",
        )
    )
    project = load_module("project_manifest", skills / "build-pc98-release" / "scripts" / "project_manifest.py")
    manifest_path = output / "project.json"
    from pc98_toolkit.gap_scan import scan

    write_json(
        output / "inventory.json", {"format": "pc98-source-inventory-v1", "streams": {original_file.name: "baseline"}}
    )
    source_files = {
        "source_inventory": output / "inventory.json",
        "engine_spec": example / "adapter.py",
        "source_text_manifest": output / "text-manifest.initial.json",
    }
    write_json(
        output / "coverage.json",
        {
            "format": "pc98-extraction-coverage-v1",
            "ok": True,
            "inputs": {role: sha256(file) for role, file in source_files.items()},
            "unresolved": [],
            "roundtrip_sha256": {original_file.name: text.digest(roundtrip)},
        },
    )
    write_json(output / "gaps.json", scan(master))
    stages = {
        "baseline": ["baseline"],
        "extract": ["source_inventory", "source_text_manifest", "extraction_coverage"],
        "terminology": ["terminology"],
        "translate": ["text_manifest"],
        "review": ["text_manifest", "terminology", "review_ledger"],
        "translation_gaps": ["text_manifest", "translation_gaps"],
        "font": ["font", "font_map", "font_report"],
        "pack": ["op_static_report"],
        "verify": ["verify"],
    }
    graph = {stage: list(stages)[max(0, i - 1) : i] for i, stage in enumerate(stages)}
    data = project.create("Synthetic PX98 example", dependencies=graph)
    artifacts = [
        ("baseline", original_file, []),
        ("source_inventory", source_files["source_inventory"], ["baseline"]),
        ("engine_spec", source_files["engine_spec"], []),
        ("source_text_manifest", source_files["source_text_manifest"], ["source_inventory", "engine_spec"]),
        ("extraction_coverage", output / "coverage.json", list(source_files)),
        ("text_manifest", output / "text-manifest.json", ["source_text_manifest"]),
        ("terminology", example / "terminology.json", []),
        ("review_ledger", output / "reviews.json", ["text_manifest", "terminology"]),
        ("translation_gaps", output / "gaps.json", ["text_manifest"]),
        ("font_map", output / "font-map.json", ["text_manifest"]),
        ("font", output / "glyphs" / "glyphs.bin", ["font_map"]),
        ("font_report", output / "glyphs" / "glyphs.json", ["font"]),
        ("pack", output / "SCENE.rebuilt.bin", ["text_manifest"]),
        ("op_static_report", output / "op-audit.json", ["text_manifest", "pack"]),
        ("verify", output / "translation-audit.json", ["font", "pack", "op_static_report"]),
    ]
    project.add_artifacts(
        data, manifest_path, [{"role": role, "path": path, "sources": sources} for role, path, sources in artifacts]
    )
    for stage, evidence in stages.items():
        project.set_stage(data, manifest_path, stage, "complete", evidence)
    project.atomic_json(manifest_path, data)
    verification = project.verify(data, manifest_path)
    if not verification["ready"] or sha256(original_file) != original_hash:
        raise RuntimeError("example verification or original preservation failed")
    report = {
        "ok": True,
        "synthetic_fixture": True,
        "original_sha256": original_hash,
        "rebuilt_sha256": sha256(output / "SCENE.rebuilt.bin"),
        "original_bytes": len(original),
        "rebuilt_bytes": len(rebuilt),
        "no_edit_identity": True,
        "semantic_reference_preserved": True,
        "project": verification,
        "commands": invocations,
    }
    write_json(output / "example-report.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / ".artifacts" / "example")
    parser.add_argument("--skills-dir", type=Path)
    args = parser.parse_args()
    try:
        report = run(args.out, args.skills_dir)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
