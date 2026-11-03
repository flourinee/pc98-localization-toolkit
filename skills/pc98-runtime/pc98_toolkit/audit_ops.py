#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Audit final consumer bytes against an engine parser, text master and original OPs."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import tempfile
from collections.abc import Sequence
from typing import Any, cast

from . import engine_adapter as engine
from . import text_manifest as tm

from .options import configured_args, read_json, SKILLS
from .errors import ToolkitError
from .contracts import AdapterFactory, AuditReport, TextManifest

FORMAT = "pc98-op-audit-v1"
PROFILE_FORMAT = "pc98-op-audit-profile-v1"
CHECKS = ("encoded_text", "controls", "no_edit_roundtrip")


def effective_projection(data: TextManifest, overrides: Sequence[str | Path] = ()) -> list[dict[str, str]]:
    return [{"id": row["id"], "file": row["file"], "scope": row["scope"],
             "text": row["translation_final"] if row["scope"] == "editable" else ""}
            for row in tm.effective_records(data, overrides)]


def input_record(path, role, expected=None, **extra):
    path = Path(path).resolve()
    raw = path.read_bytes()
    actual = tm.digest(raw)
    if expected is not None and actual != expected:
        raise ToolkitError(f"{role}: input fingerprint differs")
    return {"role": role, "path": str(path), "sha256": actual, **extra}


def load_profile(path):
    path = Path(path).resolve(); data = read_json(path)
    if data.get("format") != PROFILE_FORMAT or not isinstance(data.get("adapter_id"), str) or not data["adapter_id"]:
        raise ToolkitError("expected a versioned OP profile with adapter_id")
    if not isinstance(data.get("encoding"), str) or not data["encoding"]:
        raise ToolkitError("OP profile requires the actual target encoding")
    inputs = [input_record(path, "op_profile")]
    resolved = {}
    for key in ("adapter", "op_spec", "font_map"):
        entry = data.get(key)
        if key == "font_map" and entry is None:
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not isinstance(entry.get("sha256"), str):
            raise ToolkitError(key + " requires a path and SHA-256")
        record = input_record(path.parent / entry["path"], key, entry["sha256"])
        if key == 'op_spec' and not Path(record['path']).read_bytes().strip():
            raise ToolkitError('OP specification must not be empty')
        inputs.append(record); resolved[key] = record["path"]
    dependencies = data.get("dependencies", [])
    if not isinstance(dependencies, list):
        raise ToolkitError("OP dependencies must be a list")
    resolved["dependencies"] = []
    for entry in dependencies:
        record = input_record(path.parent / entry["path"], "adapter_dependency", entry["sha256"])
        inputs.append(record); resolved["dependencies"].append(record["path"])
    if not isinstance(data.get("fixups", {}), dict):
        raise ToolkitError("OP fixups must map source file names to declarations")
    data = copy.deepcopy(data); data["_paths"] = resolved
    return data, inputs


def load_factory(path: str | Path) -> AdapterFactory:
    path = Path(path).resolve()
    name = "_pc98_op_adapter_" + tm.digest(str(path).encode())[:16]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ToolkitError("cannot load the project OP adapter")
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(name)
    search_path = sys.path[:]
    sys.modules[name] = module
    sys.path.insert(0, str(Path(path).parent))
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
    finally:
        sys.path[:] = search_path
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
        if any(token.metadata[key] != value for key,value in record.get('metadata',{}).items() if key in token.metadata):
            raise ToolkitError('original parsed operands/metadata differ: '+record['id'])


def audit(manifest: str | Path, source_root: str | Path, rebuilt_root: str | Path,
          profile_path: str | Path, overrides: Sequence[str | Path] = ()) -> AuditReport:
    """Run one audit in a fresh interpreter; project imports never reach the caller."""
    request: dict[str, object] = {key: str(Path(value).resolve()) for key, value in {
        'manifest': manifest, 'source_root': source_root, 'rebuilt_root': rebuilt_root,
        'profile_path': profile_path}.items()}
    request['overrides'] = [str(Path(value).resolve()) for value in overrides]
    with tempfile.TemporaryDirectory(prefix='pc98-op-audit-') as temporary:
        folder = Path(temporary)
        request_path, result_path = folder / 'request.json', folder / 'result.json'
        tm.atomic_json(request_path, request)
        try:
            process = subprocess.run(
                [sys.executable, '-I', '-X', 'utf8', '-B', str(Path(__file__).with_name('audit_worker.py')),
                 str(request_path), str(result_path)],
                cwd=folder, capture_output=True, text=True, encoding='utf-8', timeout=300)
        except subprocess.TimeoutExpired as error:
            raise ToolkitError('OP adapter audit exceeded 300 seconds') from error
        if process.returncode or not result_path.is_file():
            detail = process.stderr.strip()[-2000:]
            raise ToolkitError(f'OP adapter worker failed (exit {process.returncode}): {detail}')
        return load_report(result_path)


def _audit_in_process(manifest, source_root, rebuilt_root, profile_path, overrides=()):
    data = tm.load(manifest, source_root)
    effective = effective_projection(data, overrides)
    by_id = {row["id"]: row for row in effective}
    profile, inputs = load_profile(profile_path)
    if profile["adapter_id"] != data["adapter_id"]:
        raise ToolkitError("OP profile adapter revision differs from the master")
    if set(profile.get("fixups", {})) - {entry["file"] for entry in data["files"]}:
        raise ToolkitError("fixups refer to a file outside the master")
    if not isinstance(profile.get("rebuilt_paths", {}), dict) or set(profile.get("rebuilt_paths", {})) - {entry["file"] for entry in data["files"]}:
        raise ToolkitError("rebuilt path mapping refers to an unknown source stream")
    inputs += [input_record(manifest, "manifest")]
    inputs += [input_record(path, "override", order=index) for index, path in enumerate(overrides)]
    inputs += [input_record(path, "validator") for path in
               (Path(__file__), Path(__file__).with_name('audit_worker.py'), Path(engine.__file__), Path(tm.__file__),
                Path(__file__).with_name('io.py'), Path(__file__).with_name('errors.py'),
                Path(__file__).with_name('options.py'), Path(__file__).with_name('contracts.py'),
                *(SKILLS / 'build-pc98-text-toolchain/scripts' / name for name in
                  ('engine_adapter.py', 'text_manifest.py', 'audit_ops.py', 'audit_worker.py')))]
    factory = load_factory(profile["_paths"]["adapter"])
    files = []
    for entry in data["files"]:
        name = entry["file"]
        original_path = tm.source_file(source_root, name)
        rebuilt_path = tm.source_file(rebuilt_root, profile.get("rebuilt_paths", {}).get(name, name))
        original = original_path.read_bytes(); rebuilt = rebuilt_path.read_bytes()
        inputs += [input_record(original_path, "original", entry["sha256"], file=name),
                   input_record(rebuilt_path, "rebuilt", tm.digest(rebuilt), file=name)]
        try:
            adapter = factory(profile, copy.deepcopy(entry))
            if adapter.adapter_id != data["adapter_id"]:
                raise ToolkitError("loaded adapter_id differs from the master")
            source_matches(entry, adapter.parse(original))
            translations = {record["offset"]: by_id[record["id"]]["text"] for record in entry["records"] if record["kind"] == "text"}
            fixups = tuple(engine.StructuralFixup(item["record_id"], bytes.fromhex(item["before_hex"]),
                           bytes.fromhex(item["after_hex"]), item["reason"]) for item in profile.get("fixups", {}).get(name, []))
            result = engine.EngineAdapter.audit_rebuild(adapter, original, rebuilt, translations, fixups=fixups)
        except ToolkitError as error:
            result = {"ok": False, "checks": {key: False for key in CHECKS}, "problems": [{"check": "adapter", "error": str(error)}]}
        files.append({"file": name, "original_sha256": tm.digest(original), "rebuilt_sha256": tm.digest(rebuilt), **result})
    changed = [item["role"] for item in inputs if tm.digest(Path(item["path"]).read_bytes()) != item["sha256"]]
    checks = {key: all(item["checks"][key] for item in files) for key in CHECKS}
    return {"format": FORMAT, "adapter_id": data["adapter_id"], "source_fingerprint": tm.fingerprint(tm.source_projection(data)),
            "effective_text_fingerprint": tm.fingerprint(effective), "encoding": profile["encoding"],
            "font_map_sha256": next((item["sha256"] for item in inputs if item["role"] == "font_map"), None),
            "override_sha256": [item["sha256"] for item in inputs if item["role"] == "override"],
            "inputs": inputs, "files": files, "checks": checks, "inputs_changed_during_audit": changed,
            "ok": not changed and all(checks.values()) and all(item["ok"] for item in files),
            "scope": "Final consumer byte streams parsed by the hash-bound project adapter; no native game execution. Outer containers require project decoder/readback evidence."}


def load_report(path: str | Path) -> AuditReport:
    """Parse report shape once at the external JSON boundary; never infer success."""
    report: Any = read_json(path)
    if not isinstance(report, dict) or report.get('format') != FORMAT or type(report.get('ok')) is not bool:
        raise ToolkitError('invalid OP report header')
    checks = report.get('checks')
    if not isinstance(checks, dict) or any(type(checks.get(key)) is not bool for key in CHECKS):
        raise ToolkitError('invalid OP report checks')
    for collection, required in (('files', ('file', 'original_sha256', 'rebuilt_sha256')),
                                 ('inputs', ('role', 'path', 'sha256'))):
        entries = report.get(collection)
        if not isinstance(entries, list):
            raise ToolkitError('invalid OP report ' + collection)
        for entry in entries:
            if not isinstance(entry, dict) or any(not isinstance(entry.get(key), str) for key in required):
                raise ToolkitError('invalid OP report ' + collection + ' entry')
            if collection == 'files' and (type(entry.get('ok')) is not bool or
                    not isinstance(entry.get('checks'), dict) or
                    any(type(entry['checks'].get(key)) is not bool for key in CHECKS)):
                raise ToolkitError('invalid per-file OP checks')
            if collection == 'inputs' and entry['role'] == 'override' and type(entry.get('order')) is not int:
                raise ToolkitError('invalid OP override order')
    return cast(AuditReport, report)


def validate_report(path, data, overrides=(), *, encoding=None, font_map=None):
    """Bind a completed OP audit to current source, effective text and existing artifacts."""
    if path is None:
        return {"ok": False, "status": "unverified", "problems": ["missing OP static audit; run audit_ops.py on final consumer streams"]}
    try:
        report = load_report(path)
        if report.get("format") == FORMAT and report.get("ok") is False:
            return {"ok": False, "status": "failed", "path": str(Path(path).resolve()),
                    "problems": [{"file": item.get("file"), "details": item.get("problems", [])} for item in report.get("files", [])]}
        if report.get("format") != FORMAT or report.get("ok") is not True or any(report.get("checks", {}).get(key) is not True for key in CHECKS):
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
                item.get("ok") is not True or any(item.get("checks", {}).get(key) is not True for key in CHECKS) for item in files):
            raise ToolkitError("OP report file coverage differs")
        for result, entry in zip(files, data["files"]):
            count = sum(record["kind"] != "text" for record in entry["records"])
            if result.get("original_sha256") != entry["sha256"] or result.get("source_controls") != count or result.get("rebuilt_controls") != count:
                raise ToolkitError("OP source/control coverage differs from the master")
        inputs = report.get("inputs", [])
        roles = {item["role"] for item in inputs}
        if not {"manifest", "original", "rebuilt", "adapter", "op_spec", "op_profile", "validator"} <= roles:
            raise ToolkitError("OP report lacks required input provenance")
        for role in ("original", "rebuilt"):
            relevant = [item for item in inputs if item["role"] == role]
            if [item.get("file") for item in relevant] != [item["file"] for item in files]:
                raise ToolkitError("OP report stream input set differs")
            if any(item["sha256"] != (result['original_sha256'] if role == 'original' else result['rebuilt_sha256']) for item, result in zip(relevant, files)):
                raise ToolkitError("OP file/input fingerprints differ")
        for item in inputs:
            if item["role"] != "manifest" and tm.digest(Path(item["path"]).read_bytes()) != item["sha256"]:
                raise ToolkitError("OP evidence changed: " + item["role"])
        return {"ok": True, "status": "verified", "path": str(Path(path).resolve()), "sha256": tm.digest(Path(path).read_bytes()),
                "checks": report["checks"], "files_checked": len(files), "inputs": inputs}
    except (OSError, ToolkitError, UnicodeError, json.JSONDecodeError) as error:
        return {"ok": False, "status": "unverified", "problems": [str(error)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("manifest", "source-root", "rebuilt-root", "profile", "report"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--overrides", type=Path, action="append", default=[])
    args = configured_args(parser, "build-pc98-text-toolchain", "audit_ops.py")
    try:
        result = audit(args.manifest, args.source_root, args.rebuilt_root, args.profile, args.overrides)
        if args.report.resolve() in {Path(item["path"]).resolve() for item in result["inputs"]}:
            raise ToolkitError("OP report must differ from all inputs")
        tm.atomic_json(args.report, result, backup=False)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    except Exception as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
