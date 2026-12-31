#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Audit final consumer bytes against an engine parser, text master and original OPs."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from threading import RLock
from typing import Any, cast

from . import engine_adapter as engine
from . import report_logs
from . import text_manifest as tm
from .contracts import AdapterFactory, AuditReport, GateResult, ReportInput, TextFile, TextManifest
from .errors import ToolkitError, require
from .io import CLI_ERRORS, sha256_file
from .options import ConfiguredParser, configured_args
from .static_interpreter import relative

FORMAT = "pc98-op-audit-v1"
PROFILE_FORMAT = "pc98-op-audit-profile-v1"
CHECKS = ("encoded_text", "controls", "no_edit_roundtrip")
PROFILE_ROLES = {"op_profile", "adapter", "op_spec", "font_map", "adapter_dependency"}


def effective_projection(data: TextManifest, overrides: Sequence[str | Path] = ()) -> list[dict[str, str]]:
    return [
        {
            "id": row["id"],
            "file": row["file"],
            "scope": row["scope"],
            "text": row["translation_final"] if row["scope"] == "editable" else "",
        }
        for row in tm.effective_records(data, overrides)
    ]


def input_record(
    path: str | Path, role: str, expected: str | None = None, *, content: bytes | None = None, **extra: Any
) -> ReportInput:
    path = Path(path).resolve()
    actual = tm.digest(path.read_bytes() if content is None else content)
    if expected is not None and actual != expected.lower():
        raise ToolkitError(f"{role}: input fingerprint differs")
    return cast(ReportInput, {"role": role, "path": str(path), "sha256": actual, **extra})


def _file_binding(entry: Any, role: str) -> dict[str, Any]:
    if (
        not isinstance(entry, dict)
        or not isinstance(entry.get("path"), str)
        or not entry["path"]
        or "\x00" in entry["path"]
    ):
        raise ToolkitError(f"{role} requires a file path")
    if not isinstance(entry.get("sha256"), str) or not re.fullmatch(r"[0-9a-fA-F]{64}", entry["sha256"]):
        raise ToolkitError(f"{role} requires a SHA-256")
    return entry


def load_profile(path: str | Path) -> tuple[dict[str, Any], list[ReportInput]]:
    path = Path(path).resolve()
    content = path.read_bytes()
    data = json.loads(content.decode("utf-8-sig"))
    if (
        not isinstance(data, dict)
        or data.get("format") != PROFILE_FORMAT
        or not all(isinstance(data.get(key), str) and data[key] for key in ("adapter_id", "encoding"))
    ):
        raise ToolkitError("expected a versioned OP profile with adapter_id and encoding")
    inputs = [input_record(path, "op_profile", content=content)]
    resolved: dict[str, Any] = {}
    for key in ("adapter", "op_spec", "font_map"):
        entry = data.get(key)
        if key == "font_map" and entry is None:
            continue
        entry = _file_binding(entry, key)
        source = path.parent / entry["path"]
        content = source.read_bytes()
        record = input_record(source, key, entry["sha256"], content=content)
        if key == "op_spec" and not content.strip():
            raise ToolkitError("OP specification must not be empty")
        inputs.append(record)
        resolved[key] = record["path"]
    resolved["dependencies"] = []
    dependencies = data.get("dependencies", [])
    if not isinstance(dependencies, list):
        raise ToolkitError("OP profile dependencies must be a list")
    for entry in dependencies:
        _file_binding(entry, "adapter_dependency")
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


def source_matches(entry: TextFile, tokens: Sequence[engine.Token]) -> None:
    if len(tokens) != len(entry["records"]):
        raise ToolkitError("original parser record count differs from master")
    for record, token in zip(entry["records"], tokens, strict=True):
        if (record["kind"], record["offset"], record["length"], bytes.fromhex(record["raw_hex"])) != (
            token.kind,
            token.offset,
            token.length,
            token.raw,
        ):
            raise ToolkitError("original parser identity/coverage differs: " + record["id"])
        if record["kind"] == "text" and record.get("original_text") != token.text:
            raise ToolkitError("original decoded text differs: " + record["id"])
        if record.get("name", token.name) != token.name:
            raise ToolkitError("original opcode identity differs: " + record["id"])
        if token.metadata.get("id", record["id"]) != record["id"]:
            raise ToolkitError("original stable record ID differs: " + record["id"])
        if any(
            token.metadata[key] != value for key, value in record.get("metadata", {}).items() if key in token.metadata
        ):
            raise ToolkitError("original parsed operands/metadata differ: " + record["id"])


def _linked_adapters(
    factory: AdapterFactory,
    profile: dict[str, Any],
    data: TextManifest,
    sources: dict[str, bytes],
    outputs: dict[str, bytes],
) -> tuple[dict[str, engine.EngineAdapter], dict[str, list[engine.Token]], dict[str, list[engine.Token]]]:
    """Reconstruct page bindings from the actual bytes. No build-time offsets are trusted."""
    from .page_graph import bind_pages, read_pages
    from .static_adapter import SpecAdapter

    adapter = factory(profile, copy.deepcopy(data["files"][0]))
    if not isinstance(adapter, SpecAdapter):
        raise ToolkitError("linked OP audit requires a generated spec adapter")
    links = profile["links"]
    require(isinstance(links, dict) and all(isinstance(v, str) for v in links.values()), "invalid OP page links")
    adapters, before, transfers = read_pages(adapter, sources, links)
    require(transfers.keys() == links.keys(), "indirect OP page link")
    _, after, _ = read_pages(adapter, outputs, links, output=True)
    bind_pages(adapters, before, after, transfers)
    return dict(adapters), before, after


def audit(
    manifest: str | Path,
    source_root: str | Path,
    rebuilt_root: str | Path,
    profile_path: str | Path,
    overrides: Sequence[str | Path] = (),
) -> AuditReport:
    master_bytes = Path(manifest).read_bytes()
    data = tm.validate(json.loads(master_bytes.decode("utf-8-sig")))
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
        adapters: dict[str, engine.EngineAdapter] = {}
        before: dict[str, list[engine.Token]] = {}
        after: dict[str, list[engine.Token]] = {}
        sources: dict[str, bytes] = {}
        outputs: dict[str, bytes] = {}
        if "links" in profile:
            for name in known_files:
                sources[name] = tm.source_file(source_root, name).read_bytes()
                outputs[name] = tm.source_file(
                    rebuilt_root, profile.get("rebuilt_paths", {}).get(name, name)
                ).read_bytes()
            adapters, before, after = _linked_adapters(factory, profile, data, sources, outputs)
        for entry in data["files"]:
            name = entry["file"]
            original_path = tm.source_file(source_root, name)
            rebuilt_path = tm.source_file(rebuilt_root, profile.get("rebuilt_paths", {}).get(name, name))
            original = sources[name] if adapters else original_path.read_bytes()
            rebuilt = outputs[name] if adapters else rebuilt_path.read_bytes()
            source_record = input_record(original_path, "original", entry["sha256"], content=original, file=name)
            target_record = input_record(rebuilt_path, "rebuilt", content=rebuilt, file=name)
            inputs.extend((source_record, target_record))
            try:
                adapter = adapters[name] if adapters else factory(profile, copy.deepcopy(entry))
                if adapter.adapter_id != data["adapter_id"]:
                    raise ToolkitError("loaded adapter_id differs from the master")
                tokens = before[name] if adapters else adapter.parse(original)
                source_matches(entry, tokens)
                translations = {
                    record["offset"]: by_id[record["id"]]["text"]
                    for record in entry["records"]
                    if record["kind"] == "text"
                }
                fixups = tuple(
                    engine.StructuralFixup(
                        item["record_id"],
                        bytes.fromhex(item["before_hex"]),
                        bytes.fromhex(item["after_hex"]),
                        item["reason"],
                    )
                    for item in profile.get("fixups", {}).get(name, [])
                )
                result = engine.EngineAdapter.audit_rebuild(
                    adapter,
                    original,
                    rebuilt,
                    translations,
                    fixups=fixups,
                    source_tokens=tokens,
                    target_tokens=after.get(name),
                )
            except ToolkitError as error:
                result = {
                    "ok": False,
                    "checks": {key: False for key in CHECKS},
                    "problems": [{"check": "adapter", "error": str(error)}],
                }
            files.append(
                {
                    "file": name,
                    "original_sha256": source_record["sha256"],
                    "rebuilt_sha256": target_record["sha256"],
                    **result,
                }
            )
    checks = {key: all(item["checks"][key] for item in files) for key in CHECKS}
    return cast(
        AuditReport,
        {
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
        },
    )


def _read_report(path: str | Path) -> tuple[AuditReport, str]:
    raw = Path(path).read_bytes()
    report = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(report, dict) or report.get("format") != FORMAT or not isinstance(report.get("ok"), bool):
        raise ToolkitError("invalid OP report header")
    if (
        not isinstance(report.get("checks"), dict)
        or not isinstance(report.get("files"), list)
        or not isinstance(report.get("inputs"), list)
    ):
        raise ToolkitError("invalid OP report body")
    if (
        report["ok"]
        and not {"adapter_id", "encoding", "source_fingerprint", "effective_text_fingerprint", "override_sha256"}
        <= report.keys()
    ):
        raise ToolkitError("incomplete OP report identity")
    for item in report["inputs"]:
        _file_binding(item, "OP input")
        item["path"] = str((Path(path).resolve().parent / item["path"]).resolve())
        if not isinstance(item.get("role"), str) or not item["role"]:
            raise ToolkitError("OP input requires a role")
        if item["role"] == "override" and type(item.get("order")) is not int:
            raise ToolkitError("OP override requires an integer order")
        if item["role"] in ("original", "rebuilt") and not isinstance(item.get("file"), str):
            raise ToolkitError("OP stream input requires a file name")
    for result in report["files"]:
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("file"), str)
            or not isinstance(result.get("checks"), dict)
        ):
            raise ToolkitError("invalid OP file result")
        if report["ok"] and (
            not all(isinstance(result.get(key), str) for key in ("original_sha256", "rebuilt_sha256"))
            or not all(type(result.get(key)) is int for key in ("source_controls", "rebuilt_controls"))
        ):
            raise ToolkitError("incomplete OP file fingerprints or control counts")
    return cast(AuditReport, report), tm.digest(raw)


def load_report(path: str | Path) -> AuditReport:
    return _read_report(path)[0]


def _verify_profile(report: AuditReport) -> None:
    inputs = report["inputs"]
    profiles = [item for item in inputs if item["role"] == "op_profile"]
    if len(profiles) != 1 or sum(item["role"] == "manifest" for item in inputs) != 1:
        raise ToolkitError("OP report requires one profile and one manifest")
    profile, expected = load_profile(profiles[0]["path"])

    def bindings(records: Iterable[ReportInput]) -> Counter[tuple[str, Path, str]]:
        return Counter((item["role"], Path(item["path"]).resolve(), item["sha256"].lower()) for item in records)

    if bindings(item for item in inputs if item["role"] in PROFILE_ROLES) != bindings(expected):
        raise ToolkitError("OP report inputs differ from profile bindings")
    if report["adapter_id"] != profile["adapter_id"] or report["encoding"] != profile["encoding"]:
        raise ToolkitError("OP report adapter or encoding differs from profile")
    font_hash = next((item["sha256"] for item in expected if item["role"] == "font_map"), None)
    if report.get("font_map_sha256") != font_hash:
        raise ToolkitError("OP report font map differs from profile")


def _verify_streams(report: AuditReport, data: TextManifest) -> None:
    files = report["files"]
    names = [entry["file"] for entry in data["files"]]
    if [item["file"] for item in files] != names:
        raise ToolkitError("OP report file coverage differs")
    for result, entry in zip(files, data["files"], strict=True):
        if result.get("ok") is not True or any(result["checks"].get(key) is not True for key in CHECKS):
            raise ToolkitError("OP file checks are incomplete or failed")
        count = sum(record["kind"] != "text" for record in entry["records"])
        if (
            result["original_sha256"].lower() != entry["sha256"].lower()
            or result["source_controls"] != count
            or result["rebuilt_controls"] != count
        ):
            raise ToolkitError("OP source/control coverage differs from the master")
    for role in ("original", "rebuilt"):
        relevant = [item for item in report["inputs"] if item["role"] == role]
        if [item["file"] for item in relevant] != names:
            raise ToolkitError("OP report stream input set differs")
        for item, result in zip(relevant, files, strict=True):
            stream_hash = result["original_sha256"] if role == "original" else result["rebuilt_sha256"]
            if item["sha256"].lower() != stream_hash.lower():
                raise ToolkitError("OP file/input fingerprints differ")


def _check_report(
    path: str | Path,
    data: TextManifest,
    *,
    overrides: Sequence[str | Path] = (),
    encoding: str | None = None,
    font_map: str | Path | None = None,
    use_report_inputs: bool = False,
) -> GateResult:
    report, checksum = _read_report(path)
    if not report["ok"]:
        return {
            "ok": False,
            "status": "failed",
            "path": str(Path(path).resolve()),
            "problems": [{"file": item["file"], "details": item.get("problems", [])} for item in report["files"]],
        }
    if any(report["checks"].get(key) is not True for key in CHECKS):
        raise ToolkitError("OP report is incomplete or failed")
    if report["adapter_id"] != data["adapter_id"] or report["source_fingerprint"] != tm.fingerprint(
        tm.source_projection(data)
    ):
        raise ToolkitError("OP report source/adapter is stale")
    _verify_profile(report)
    _verify_streams(report, data)
    inputs = report["inputs"]
    layers = sorted((item for item in inputs if item["role"] == "override"), key=lambda item: item["order"])
    if [item["order"] for item in layers] != list(range(len(layers))):
        raise ToolkitError("OP override order is incomplete or duplicated")
    layer_hashes = [item["sha256"].lower() for item in layers]
    if report["override_sha256"] != layer_hashes:
        raise ToolkitError("OP override fingerprints differ from report inputs")
    if use_report_inputs:
        overrides = [item["path"] for item in layers]
    else:
        if encoding is not None and report["encoding"] != encoding:
            raise ToolkitError("OP report encoding differs")
        if report.get("font_map_sha256") != (sha256_file(font_map) if font_map else None):
            raise ToolkitError("OP report font map differs")
        if layer_hashes != [sha256_file(item) for item in overrides]:
            raise ToolkitError("OP report override order/content is stale")
    for item in inputs:
        # load_profile already checked its bindings. Draft-only manifest edits are allowed.
        if item["role"] == "manifest" or item["role"] in PROFILE_ROLES:
            continue
        if sha256_file(item["path"]) != item["sha256"].lower():
            raise ToolkitError("OP evidence changed: " + item["role"])
    if report["effective_text_fingerprint"] != tm.fingerprint(effective_projection(data, overrides)):
        raise ToolkitError("OP report does not cover current final translations")
    return {
        "ok": True,
        "status": "verified",
        "path": str(Path(path).resolve()),
        "sha256": checksum,
        "checks": report["checks"],
        "files_checked": len(report["files"]),
        "inputs": inputs,
    }


def validate_report(
    path: str | Path | None,
    data: TextManifest,
    overrides: Sequence[str | Path] = (),
    *,
    encoding: str | None = None,
    font_map: str | Path | None = None,
) -> GateResult:
    if path is None:
        return {
            "ok": False,
            "status": "unverified",
            "problems": ["missing OP static audit; run audit_ops.py on final consumer streams"],
        }
    try:
        return _check_report(path, data, overrides=overrides, encoding=encoding, font_map=font_map)
    except (OSError, ToolkitError, UnicodeError, json.JSONDecodeError) as error:
        return {"ok": False, "status": "unverified", "problems": [f"{error}. Rerun audit_ops.py."]}


def validate_project_report(path: str | Path, data: TextManifest) -> GateResult:
    """Check the project's recorded layers and map against the current profile and files."""
    return _check_report(path, data, use_report_inputs=True)


def main() -> int:
    parser = ConfiguredParser(description=__doc__)
    for key in ("manifest", "source-root", "rebuilt-root", "profile", "report"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--overrides", type=Path, action="append", default=[])
    report_logs.add_log_options(parser)
    args = configured_args(parser, "build-pc98-text-toolchain", "audit_ops.py")
    try:
        report_logs.preflight(args, args.report)
        with redirect_stdout(sys.stderr):
            result = audit(args.manifest, args.source_root, args.rebuilt_root, args.profile, args.overrides)
        if args.report.resolve() in {Path(item["path"]).resolve() for item in result["inputs"]}:
            raise ToolkitError("OP report must differ from all inputs")
        for item in result["inputs"]:
            item["path"] = relative(item["path"], args.report.resolve().parent)
        tm.atomic_json(args.report, result, backup=False)
        if args.log_dir or args.summary:
            report_logs.emit(result, args, args.report)
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    except CLI_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
