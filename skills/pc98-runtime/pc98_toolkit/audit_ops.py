#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Audit final consumer bytes against an engine parser, text master and original OPs."""
from __future__ import annotations

import argparse
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, redirect_stdout
import copy
import importlib.util
import json
from pathlib import Path
import sys
from threading import RLock
from typing import Any, cast

from . import engine_adapter as engine
from . import text_manifest as tm
from .contracts import AdapterFactory, AuditReport, TextManifest
from .errors import ToolkitError
from .io import CLI_ERRORS, read_json
from .options import configured_args

FORMAT = "pc98-op-audit-v1"
PROFILE_FORMAT = "pc98-op-audit-profile-v1"
CHECKS = ("encoded_text", "controls", "no_edit_roundtrip")


def effective_projection(data: TextManifest, overrides: Sequence[str | Path] = ()) -> list[dict[str, str]]:
    return [
        {"id": row["id"], "file": row["file"], "scope": row["scope"],
         "text": row["translation_final"] if row["scope"] == "editable" else ""}
        for row in tm.effective_records(data, overrides)
    ]


def input_record(path, role, expected=None, *, content=None, **extra):
    path = Path(path).resolve()
    actual = tm.digest(path.read_bytes() if content is None else content)
    if expected is not None and actual != expected.lower():
        raise ToolkitError(f"{role}: input fingerprint differs")
    return {"role": role, "path": str(path), "sha256": actual, **extra}


def load_profile(path):
    path = Path(path).resolve()
    content = path.read_bytes()
    data = json.loads(content.decode("utf-8-sig"))
    if data.get("format") != PROFILE_FORMAT or not data.get("adapter_id") or not data.get("encoding"):
        raise ToolkitError("expected a versioned OP profile with adapter_id and encoding")
    inputs = [input_record(path, "op_profile", content=content)]
    resolved: dict[str, Any] = {}
    for key in ("adapter", "op_spec", "font_map"):
        entry = data.get(key)
        if key == "font_map" and entry is None:
            continue
        if not isinstance(entry, dict) or not entry.get("path") or not entry.get("sha256"):
            raise ToolkitError(key + " requires a path and SHA-256")
        source = path.parent / entry["path"]
        content = source.read_bytes()
        record = input_record(source, key, entry["sha256"], content=content)
        if key == "op_spec" and not content.strip():
            raise ToolkitError("OP specification must not be empty")
        inputs.append(record)
        resolved[key] = record["path"]
    resolved["dependencies"] = []
    for entry in data.get("dependencies", []):
        record = input_record(path.parent / entry["path"], "adapter_dependency", entry["sha256"])
        inputs.append(record)
        resolved["dependencies"].append(record["path"])
    return {**data, "_paths": resolved}, inputs


_import_lock = RLock()


@contextmanager
def _project_imports(folder: Path, transient: str | None = None) -> Iterator[None]:
    local = {p.stem for p in folder.glob("*.py")} | {p.parent.name for p in folder.glob("*/__init__.py")}

    def owned(name: str) -> bool:
        return name == transient or name.partition(".")[0] in local

    with _import_lock:
        previous = {name: sys.modules.pop(name) for name in list(sys.modules) if owned(name)}
        sys.path.insert(0, str(folder))
        try:
            yield
        finally:
            sys.path.remove(str(folder))
            for name in list(sys.modules):
                if owned(name):
                    del sys.modules[name]
            sys.modules.update(previous)


def load_factory(path: str | Path) -> AdapterFactory:
    path = Path(path).resolve()
    with _project_imports(path.parent):
        return _load_factory(path)


def _module_name(path: Path) -> str:
    return "_pc98_op_adapter_" + tm.digest(str(path).encode())[:16]


def _load_factory(path: Path) -> AdapterFactory:
    name = _module_name(path)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ToolkitError("cannot load the project OP adapter")
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        factory = getattr(module, "create_adapter", None)
        if not callable(factory):
            raise ToolkitError("project adapter must expose create_adapter(profile, file_entry)")
    except BaseException:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        raise
    return cast(AdapterFactory, factory)


def source_matches(entry, tokens):
    if len(tokens) != len(entry["records"]):
        raise ToolkitError("original parser record count differs from master")
    for record, token in zip(entry["records"], tokens):
        if (record["kind"], record["offset"], record["length"], bytes.fromhex(record["raw_hex"])) != (token.kind, token.offset, token.length, token.raw):
            raise ToolkitError("original parser identity/coverage differs: " + record["id"])
        if record["kind"] == "text" and record["original_text"] != token.text:
            raise ToolkitError("original decoded text differs: " + record["id"])
        if record.get("name", token.name) != token.name:
            raise ToolkitError("original opcode identity differs: " + record["id"])
        if token.metadata.get("id", record["id"]) != record["id"]:
            raise ToolkitError("original stable record ID differs: " + record["id"])
        if any(token.metadata[key] != value for key, value in record.get("metadata", {}).items() if key in token.metadata):
            raise ToolkitError("original parsed operands/metadata differ: " + record["id"])


def audit(manifest: str | Path, source_root: str | Path, rebuilt_root: str | Path,
          profile_path: str | Path, overrides: Sequence[str | Path] = ()) -> AuditReport:
    master_bytes = Path(manifest).read_bytes()
    data = tm.validate(json.loads(master_bytes.decode('utf-8-sig')))
    effective = effective_projection(data, overrides)
    by_id = {row["id"]: row for row in effective}
    profile, inputs = load_profile(profile_path)
    if profile["adapter_id"] != data["adapter_id"]:
        raise ToolkitError("OP profile adapter revision differs from the master")
    known_files = {entry["file"] for entry in data["files"]}
    if set(profile.get("fixups", {})) - known_files:
        raise ToolkitError("fixups refer to a file outside the master")
    if set(profile.get("rebuilt_paths", {})) - known_files:
        raise ToolkitError("rebuilt path mapping refers to an unknown source stream")
    inputs += [input_record(manifest, "manifest", content=master_bytes)]
    inputs += [input_record(path, "override", order=index) for index, path in enumerate(overrides)]
    adapter_path = Path(profile["_paths"]["adapter"]).resolve()
    with _project_imports(adapter_path.parent, _module_name(adapter_path)):
        factory = _load_factory(adapter_path)
        files = []
        for entry in data["files"]:
            name = entry["file"]
            original_path = tm.source_file(source_root, name)
            rebuilt_path = tm.source_file(rebuilt_root, profile.get("rebuilt_paths", {}).get(name, name))
            original = original_path.read_bytes()
            rebuilt = rebuilt_path.read_bytes()
            source_record = input_record(original_path, "original", entry["sha256"], content=original, file=name)
            target_record = input_record(rebuilt_path, "rebuilt", content=rebuilt, file=name)
            inputs.extend((source_record, target_record))
            try:
                adapter = factory(profile, copy.deepcopy(entry))
                if adapter.adapter_id != data["adapter_id"]:
                    raise ToolkitError("loaded adapter_id differs from the master")
                source_matches(entry, adapter.parse(original))
                translations = {record["offset"]: by_id[record["id"]]["text"] for record in entry["records"] if record["kind"] == "text"}
                fixups = tuple(
                    engine.StructuralFixup(item["record_id"], bytes.fromhex(item["before_hex"]), bytes.fromhex(item["after_hex"]), item["reason"])
                    for item in profile.get("fixups", {}).get(name, [])
                )
                result = engine.EngineAdapter.audit_rebuild(adapter, original, rebuilt, translations, fixups=fixups)
            except ToolkitError as error:
                result = {"ok": False, "checks": {key: False for key in CHECKS}, "problems": [{"check": "adapter", "error": str(error)}]}
            files.append({"file": name, "original_sha256": source_record["sha256"], "rebuilt_sha256": target_record["sha256"], **result})
    checks = {key: all(item["checks"][key] for item in files) for key in CHECKS}
    return cast(AuditReport, {
        "format": FORMAT,
        "adapter_id": data["adapter_id"],
        "source_fingerprint": tm.fingerprint(tm.source_projection(data)),
        "effective_text_fingerprint": tm.fingerprint(effective),
        "encoding": profile["encoding"],
        "font_map_sha256": next((item["sha256"] for item in inputs if item["role"] == "font_map"), None),
        "override_sha256": [item["sha256"] for item in inputs if item["role"] == "override"],
        "inputs": inputs,
        "files": files,
        "checks": checks,
        "ok": all(checks.values()) and all(item["ok"] for item in files),
    })


def load_report(path: str | Path) -> AuditReport:
    report: Any = read_json(path)
    if not isinstance(report, dict) or report.get("format") != FORMAT or not isinstance(report.get("ok"), bool):
        raise ToolkitError("invalid OP report header")
    if not isinstance(report.get("checks"), dict) or not isinstance(report.get("files"), list) or not isinstance(report.get("inputs"), list):
        raise ToolkitError("invalid OP report body")
    return cast(AuditReport, report)


def validate_report(path, data, overrides=(), *, encoding=None, font_map=None):
    if path is None:
        return {"ok": False, "status": "unverified", "problems": ["missing OP static audit; run audit_ops.py on final consumer streams"]}
    try:
        report = load_report(path)
        if report["ok"] is False:
            return {
                "ok": False,
                "status": "failed",
                "path": str(Path(path).resolve()),
                "problems": [{"file": item.get("file"), "details": item.get("problems", [])} for item in report.get("files", [])],
            }
        if any(report["checks"].get(key) is not True for key in CHECKS):
            raise ToolkitError("OP report is incomplete or failed")
        if report.get("adapter_id") != data["adapter_id"] or report.get("source_fingerprint") != tm.fingerprint(tm.source_projection(data)):
            raise ToolkitError("OP report source/adapter is stale")
        if report.get("effective_text_fingerprint") != tm.fingerprint(effective_projection(data, overrides)):
            raise ToolkitError("OP report does not cover current final translations")
        if report.get("override_sha256") != [tm.digest(Path(item).read_bytes()) for item in overrides]:
            raise ToolkitError("OP report override order/content is stale")
        if encoding is not None and report.get("encoding") != encoding:
            raise ToolkitError("OP report encoding differs")
        if report.get("font_map_sha256") != (tm.digest(Path(font_map).read_bytes()) if font_map else None):
            raise ToolkitError("OP report font map differs")
        files = report.get("files", [])
        if [item["file"] for item in files] != [item["file"] for item in data["files"]] or any(
            item.get("ok") is not True or any(item.get("checks", {}).get(key) is not True for key in CHECKS) for item in files
        ):
            raise ToolkitError("OP report file coverage differs")
        for result, entry in zip(files, data["files"]):
            count = sum(record["kind"] != "text" for record in entry["records"])
            if result.get("original_sha256") != entry["sha256"] or result.get("source_controls") != count or result.get("rebuilt_controls") != count:
                raise ToolkitError("OP source/control coverage differs from the master")
        inputs = report.get("inputs", [])
        roles = {item["role"] for item in inputs}
        if not {"manifest", "original", "rebuilt", "adapter", "op_spec", "op_profile"} <= roles:
            raise ToolkitError("OP report lacks required input provenance")
        for role in ("original", "rebuilt"):
            relevant = [item for item in inputs if item["role"] == role]
            if [item.get("file") for item in relevant] != [item["file"] for item in files]:
                raise ToolkitError("OP report stream input set differs")
            if any(item["sha256"] != (result["original_sha256"] if role == "original" else result["rebuilt_sha256"]) for item, result in zip(relevant, files)):
                raise ToolkitError("OP file/input fingerprints differ")
        for item in inputs:
            if item["role"] != "manifest" and tm.digest(Path(item["path"]).read_bytes()) != item["sha256"]:
                raise ToolkitError("OP evidence changed: " + item["role"])
        return {
            "ok": True,
            "status": "verified",
            "path": str(Path(path).resolve()),
            "sha256": tm.digest(Path(path).read_bytes()),
            "checks": report["checks"],
            "files_checked": len(files),
            "inputs": inputs,
        }
    except (OSError, ToolkitError, KeyError, TypeError, UnicodeError, json.JSONDecodeError) as error:
        return {"ok": False, "status": "unverified", "problems": [str(error)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("manifest", "source-root", "rebuilt-root", "profile", "report"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--overrides", type=Path, action="append", default=[])
    args = configured_args(parser, "build-pc98-text-toolchain", "audit_ops.py")
    try:
        with redirect_stdout(sys.stderr):
            result = audit(args.manifest, args.source_root, args.rebuilt_root, args.profile, args.overrides)
        if args.report.resolve() in {Path(item["path"]).resolve() for item in result["inputs"]}:
            raise ToolkitError("OP report must differ from all inputs")
        tm.atomic_json(args.report, result, backup=False)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    except CLI_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
