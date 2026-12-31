#!/usr/bin/env python3
"""Canonical PC-98 text manifest, validated CSV views, and explicit v1 migration."""

from __future__ import annotations

import copy
import csv
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from .binary import check_int
from .binary import safe_relative_posix as safe_relative
from .contracts import CsvLayout, EffectiveRecord, TextFile, TextManifest, TextRecord, check_fields
from .errors import ToolkitError
from .io import CLI_ERRORS, atomic_csv, publish_directory
from .io import atomic_json as _atomic_json
from .io import digest as digest
from .io import fingerprint as fingerprint
from .io import read_json as read_json
from .options import ConfiguredParser, configured_args, project_vcs_enabled

FORMAT = "pc98-text-manifest-v2"
TRANSLATION_FIELDS = ("translation_draft", "translation_second", "translation_final")
LEGACY_EDITABLE = ("translation_draft", "translation_final", "notes")
EDITABLE = TRANSLATION_FIELDS + ("notes",)
FIXED = (
    "id",
    "file",
    "offset",
    "length",
    "raw_hex",
    "codec",
    "original_text",
    "speaker",
    "scene",
    "scope",
    "byte_limit",
)
FIELDS = FIXED + EDITABLE + ("source_fingerprint", "translation_fingerprint")
MINIMAL_FIELDS = ("id", "offset") + TRANSLATION_FIELDS
MINIMAL_FORMAT = "pc98-minimal-text-view-v1"
SCOPES = {"editable", "structural", "resource_key", "empty", "out_of_scope"}


def source_file(root: str | Path, name: str) -> Path:
    root = Path(root).resolve()
    path = (root / safe_relative(name)).resolve()
    if not path.is_relative_to(root):
        raise ToolkitError(f"source escapes root: {name}")
    return path


def atomic_json(path: str | Path, data: object, *, expected: str | None = None, backup: bool = False) -> None:
    _atomic_json(path, data, expected=expected, backup=backup and not project_vcs_enabled(path))


def text_records(data: TextManifest) -> Iterator[tuple[TextFile, TextRecord]]:
    """Yield text records from a manifest whose shape/coverage the caller established."""
    for entry in data["files"]:
        for record in entry["records"]:
            if record["kind"] == "text":
                yield entry, cast(TextRecord, record)


def source_projection(data: TextManifest) -> dict[str, Any]:
    """Project valid source data without translation layers."""
    source: dict[str, Any] = {k: v for k, v in data.items() if k != "translation_imports"}
    source.setdefault("context", {})
    source["files"] = [
        {
            **entry,
            "records": [
                {k: v for k, v in r.items() if k not in EDITABLE} if r["kind"] == "text" else r
                for r in entry["records"]
            ],
        }
        for entry in data["files"]
    ]
    return source


def _validate_record_scope(record: dict[str, Any], identifier: str) -> None:
    if record["kind"] == "text":
        for field in ("original_text", *LEGACY_EDITABLE):
            if not isinstance(record.get(field), str):
                raise ToolkitError(f"{identifier}: {field} must be a string")
        if not isinstance(record.get("translation_second", ""), str):
            raise ToolkitError(f"{identifier}: translation_second must be a string")
        scope = record.get("scope")
        reason = record.get("scope_reason")
        if (
            not isinstance(scope, str)
            or scope not in SCOPES
            or (scope != "editable" and (not isinstance(reason, str) or not reason))
        ):
            raise ToolkitError(f"{identifier}: invalid scope/reason")
        if scope == "empty" and record["original_text"]:
            raise ToolkitError(f"{identifier}: nonempty source has empty scope")
    else:
        if any(not isinstance(record.get(key, ""), str) for key in ("original_text", *EDITABLE)):
            raise ToolkitError(f"{identifier}: invalid optional text field")
        if "scope" in record and (not isinstance(record["scope"], str) or record["scope"] not in SCOPES):
            raise ToolkitError(f"{identifier}: invalid scope")


def _validate_record(record: Any, ids: set[str], cursor: int) -> bytes:
    if not isinstance(record, dict) or not {"id", "kind", "offset", "length", "raw_hex"} <= record.keys():
        raise ToolkitError("record is missing required fields")
    identifier = record["id"]
    if not isinstance(identifier, str) or not identifier or identifier in ids:
        raise ToolkitError(f"missing/duplicate record id: {identifier}")
    check_fields(record, TextRecord, identifier)
    ids.add(identifier)
    if (
        type(record["length"]) is not int
        or not isinstance(record["raw_hex"], str)
        or len(record["raw_hex"]) != 2 * record["length"]
    ):
        raise ToolkitError(f"{identifier}: invalid raw_hex")
    try:
        raw = bytes.fromhex(record["raw_hex"])
    except (ValueError, TypeError) as error:
        raise ToolkitError(f"{identifier}: invalid raw_hex") from error
    if any(key in record and not isinstance(record[key], dict) for key in ("parameters", "metadata")):
        raise ToolkitError(f"{identifier}: parameters and metadata must be objects")
    if any(
        key in record and not isinstance(record[key], str)
        for key in (
            "name",
            "visible_output",
            "rendered_text",
            "codec",
            "speaker",
            "addressee",
            "scene",
            "scope_reason",
        )
    ):
        raise ToolkitError(f"{identifier}: invalid string field")
    if type(record["offset"]) is not int or not isinstance(record["kind"], str) or not record["kind"]:
        raise ToolkitError(f"{identifier}: invalid token kind or byte range")
    if record["offset"] != cursor or record["length"] <= 0 or len(raw) != record["length"]:
        raise ToolkitError(f"coverage gap/overlap or raw length mismatch: {identifier}")
    if record.get("byte_limit") is not None:
        check_int(record["byte_limit"], "byte_limit", low=0)
    if type(record.get("locked", False)) is not bool:
        raise ToolkitError(f"{identifier}: locked must be boolean")
    _validate_record_scope(record, identifier)
    return raw


def validate(data: Any, source_root: str | Path | None = None) -> TextManifest:
    """Establish manifest format, contiguous byte coverage and source hash identity."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ToolkitError("expected pc98-text-manifest-v2; migrate legacy data explicitly")
    check_fields(data, TextManifest, "text manifest")
    if not isinstance(data.get("adapter_version", ""), str):
        raise ToolkitError("adapter_version must be a string")
    if not isinstance(data.get("adapter_id"), str) or not data["adapter_id"] or data["adapter_id"] == "unknown":
        raise ToolkitError("a verified adapter_id is required")
    if not isinstance(data.get("files"), list) or not data["files"]:
        raise ToolkitError("files must be a nonempty list")
    if not isinstance(data.get("context", {}), dict):
        raise ToolkitError("context must be an object")
    history = data.get("translation_imports", [])
    if not isinstance(history, list) or any(not isinstance(row, dict) for row in history):
        raise ToolkitError("translation_imports must be an array of objects")
    files: set[str] = set()
    ids: set[str] = set()
    for entry in data["files"]:
        if not isinstance(entry, dict) or not {"file", "size", "sha256", "records"} <= entry.keys():
            raise ToolkitError("file entry is missing required fields")
        check_fields(entry, TextFile, "file entry")
        if not isinstance(entry.get("consumer", {}), dict):
            raise ToolkitError("consumer must be an object")
        if (
            not isinstance(entry["file"], str)
            or type(entry["size"]) is not int
            or not isinstance(entry["sha256"], str)
            or not isinstance(entry["records"], list)
        ):
            raise ToolkitError("invalid file name, size, digest or record list")
        name = safe_relative(entry["file"])
        if name in files:
            raise ToolkitError(f"duplicate file: {name}")
        files.add(name)
        cursor, raw_file = 0, bytearray()
        for record in entry["records"]:
            raw = _validate_record(record, ids, cursor)
            cursor += len(raw)
            raw_file.extend(raw)
        if cursor != entry["size"] or digest(raw_file) != entry["sha256"].lower():
            raise ToolkitError(f"file coverage/hash mismatch: {name}")
        if source_root is not None and source_file(source_root, name).read_bytes() != raw_file:
            raise ToolkitError(f"original file differs: {name}")
    return cast(TextManifest, data)


def load(path: str | Path, source_root: str | Path | None = None) -> TextManifest:
    return validate(read_json(path), source_root)


def create(parser_data: Mapping[str, Any], source_root: str | Path) -> TextManifest:
    data = {k: copy.deepcopy(v) for k, v in parser_data.items() if k in TextManifest.__annotations__ and k != "format"}
    data["format"] = FORMAT
    for entry in data["files"]:
        entry["file"] = safe_relative(entry["file"])
        raw = source_file(source_root, entry["file"]).read_bytes()
        actual_hash = digest(raw)
        if entry.get("sha256") and str(entry["sha256"]).lower() != actual_hash:
            raise ToolkitError("declared source hash differs")
        if "size" in entry and entry["size"] != len(raw):
            raise ToolkitError("declared source size differs")
        entry.update(size=len(raw), sha256=actual_hash)
        for record in entry["records"]:
            record.setdefault("id", f"{entry['file']}:0x{record['offset']:X}")
            if record["kind"] == "text":
                for field in EDITABLE:
                    record.setdefault(field, "")
                record.setdefault("scope", "editable" if record.get("original_text") else "empty")
                if record["scope"] == "empty":
                    record.setdefault("scope_reason", "empty source")
    return validate(data)


def row_for(entry: TextFile, record: TextRecord) -> dict[str, str]:
    row = {field: str(record.get(field, "")) if record.get(field) is not None else "" for field in FIXED + EDITABLE}
    row.update(file=entry["file"], offset=f"0x{record['offset']:X}", length=str(record["length"]))
    row["source_fingerprint"] = fingerprint(
        {"file_sha256": entry["sha256"], "record": {k: v for k, v in record.items() if k not in EDITABLE}}
    )
    row["translation_fingerprint"] = fingerprint({k: record.get(k, "") for k in EDITABLE})
    return row


def minimal_identity_path(csv_path: str | Path) -> Path:
    return Path(str(csv_path) + ".identity.json")


def export_views(
    data: TextManifest, csv_path: str | Path, controls_path: str | Path, layout: CsvLayout = "full"
) -> None:
    outputs = [Path(csv_path).resolve(), Path(controls_path).resolve()]
    if layout == "minimal":
        outputs.append(minimal_identity_path(csv_path).resolve())
    if len(set(outputs)) != len(outputs):
        raise ToolkitError("CSV, controls and identity sidecar must be distinct")
    views = [row_for(e, r) for e, r in text_records(data)]
    for path in (csv_path, controls_path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    fields = MINIMAL_FIELDS if layout == "minimal" else FIELDS
    rows = ({key: row[key] for key in fields} for row in views)
    if layout == "minimal":
        identity = {
            "format": MINIMAL_FORMAT,
            "source_fingerprint": fingerprint(source_projection(data)),
            "records": [
                {key: row[key] for key in ("id", "offset", "source_fingerprint", "translation_fingerprint")}
                for row in views
            ],
        }
        identity["fingerprint"] = fingerprint(identity)
        target = Path(csv_path).resolve()
        with tempfile.TemporaryDirectory(dir=target.parent) as folder:
            stage = Path(folder)
            atomic_csv(stage / target.name, fields, rows)
            atomic_json(minimal_identity_path(stage / target.name), identity)
            publish_directory(stage, target.parent, replace=True)
    else:
        atomic_csv(csv_path, fields, rows)
    controls: dict[str, Any] = {"format": "pc98-controls-v1", "adapter_id": data["adapter_id"], "files": []}
    for entry in data["files"]:
        controls["files"].append(
            {
                **{k: entry[k] for k in ("file", "size", "sha256")},
                "records": [r for r in entry["records"] if r["kind"] != "text"],
            }
        )
    atomic_json(controls_path, controls)


def import_view(data: TextManifest, csv_path: str | Path, layout: CsvLayout = "full") -> TextManifest:
    result = copy.deepcopy(data)
    expected = {r["id"]: (e, r) for e, r in text_records(result)}
    with Path(csv_path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if len(reader.fieldnames or []) != len(set(reader.fieldnames or [])):
            raise ToolkitError("duplicate CSV columns")
        headers = set(reader.fieldnames or [])
        if layout == "minimal" and headers != set(MINIMAL_FIELDS):
            raise ToolkitError("minimal CSV must contain exactly id, offset, draft, second and final")
        if layout == "full" and set(FIELDS) - {"translation_second"} - headers:
            raise ToolkitError("not a complete fingerprinted CSV view")
        rows = list(reader)
        if any(None in row or any(v is None for v in row.values()) for row in rows):
            raise ToolkitError("CSV row width differs from header")
    frozen = {}
    if layout == "minimal":
        identity = read_json(minimal_identity_path(csv_path))
        if identity.get("format") != MINIMAL_FORMAT or identity.get("fingerprint") != fingerprint(
            {k: v for k, v in identity.items() if k != "fingerprint"}
        ):
            raise ToolkitError("minimal CSV identity sidecar is invalid")
        if identity.get("source_fingerprint") != fingerprint(source_projection(data)):
            raise ToolkitError("minimal CSV source/adapter/context is stale")
        frozen = {row["id"]: row for row in identity["records"]}
        if len(frozen) != len(identity["records"]) or set(frozen) != set(expected):
            raise ToolkitError("minimal CSV identity set differs")
    seen = set()
    for row in rows:
        identifier = row["id"]
        if identifier in seen or identifier not in expected:
            raise ToolkitError(f"duplicate/unknown id: {identifier}")
        seen.add(identifier)
        entry, record = expected[identifier]
        record_fields = cast(dict[str, Any], record)
        edits: tuple[str, ...]
        current = row_for(entry, record)
        if layout == "minimal":
            if row["offset"] != frozen[identifier]["offset"] or any(
                frozen[identifier][key] != current[key]
                for key in ("offset", "source_fingerprint", "translation_fingerprint")
            ):
                raise ToolkitError(f"changed identity or stale translation: {identifier}")
            edits = TRANSLATION_FIELDS
        else:
            if any(row[k] != current[k] for k in FIXED + ("source_fingerprint",)):
                raise ToolkitError(f"changed identity or stale translation: {identifier}")
            fingerprints = {current["translation_fingerprint"]}
            if "translation_second" not in headers and not record.get("translation_second"):
                fingerprints.add(fingerprint({key: record_fields[key] for key in LEGACY_EDITABLE}))
            if row["translation_fingerprint"] not in fingerprints:
                raise ToolkitError(f"changed identity or stale translation: {identifier}")
            edits = tuple(key for key in EDITABLE if key in headers)
        if (record["scope"] != "editable" or record.get("locked")) and any(row[k] != current[k] for k in edits):
            raise ToolkitError(f"locked/non-editable text: {identifier}")
        for field in edits:
            if field != "translation_second" or row[field] or field in record:
                record_fields[field] = row[field]
    if seen != set(expected):
        raise ToolkitError("CSV view ID set differs from manifest")
    return result


def effective_records(data: TextManifest, overrides: Sequence[str | Path] = ()) -> list[EffectiveRecord]:
    records: dict[str, EffectiveRecord] = {
        r["id"]: {
            **r,
            "file": e["file"],
            "effective_text": r["translation_final"] or r["original_text"],
            "effective_source": "translation_final" if r["translation_final"] else "original_text",
        }
        for e, r in text_records(data)
    }
    for path in overrides:
        layer = read_json(path)
        items = layer.get("overrides") if isinstance(layer, dict) else layer
        if not isinstance(items, list):
            raise ToolkitError("override layer must contain an overrides list")
        seen = set()
        for item in items:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("id"), str)
                or not isinstance(item.get("translation_final"), str)
            ):
                raise ToolkitError(f"{path}: override requires a string id and translation_final")
            identifier = item["id"]
            if identifier in seen or identifier not in records:
                raise ToolkitError(f"duplicate/unknown override: {identifier}")
            seen.add(identifier)
            record = records[identifier]
            if record.get("locked") or record["scope"] != "editable":
                raise ToolkitError(f"override of locked or noneditable record: {identifier}")
            if item.get("source_sha256") != digest(record["original_text"].encode("utf-8")):
                raise ToolkitError(f"override source fingerprint mismatch: {identifier}")
            if item.get("expected_translation_sha256") != digest(record["effective_text"].encode("utf-8")):
                raise ToolkitError(f"override current translation fingerprint mismatch: {identifier}")
            record.update(
                {
                    "translation_final": item["translation_final"],
                    "effective_text": item["translation_final"] or record["original_text"],
                    "effective_source": str(path),
                }
            )
    return list(records.values())


def migrate(
    old: dict[str, Any],
    csv_path: str | Path,
    controls: dict[str, Any],
    source_root: str | Path,
    first_field: str = "translation_draft",
    final_field: str = "translation_final",
) -> TextManifest:
    if old.get("format") != "pc98-stream-manifest-v1" or controls.get("format") != "pc98-controls-v1":
        raise ToolkitError("expected legacy stream manifest and controls v1")
    if old.get("adapter_id") != controls.get("adapter_id"):
        raise ToolkitError("legacy adapter revisions disagree")
    with Path(csv_path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"id", "file", "offset", "length", "raw_hex", "original_text", first_field, final_field}
        if required - set(reader.fieldnames or []):
            raise ToolkitError("legacy CSV missing required or explicitly mapped columns")
        rows = list(reader)
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows):
        raise ToolkitError("duplicate legacy CSV IDs")
    ctl = {e["file"]: e for e in controls["files"]}
    if len(ctl) != len(controls["files"]) or set(ctl) != {e["file"] for e in old["files"]}:
        raise ToolkitError("legacy controls file set differs")
    data, used = copy.deepcopy(old), set()
    for entry in data["files"]:
        control = ctl[entry["file"]]
        if any(entry.get(k) != control.get(k) for k in ("size", "sha256")):
            raise ToolkitError("legacy control source identity differs")
        if [r for r in entry["records"] if r["kind"] != "text"] != control["records"]:
            raise ToolkitError("legacy controls differ from stream records")
        for record in entry["records"]:
            if record["kind"] != "text":
                continue
            row = by_id.get(record["id"])
            if (
                row is None
                or row["file"] != entry["file"]
                or int(row["offset"], 0) != record["offset"]
                or int(row["length"], 0) != record["length"]
            ):
                raise ToolkitError("legacy row missing or identity differs")
            used.add(row["id"])
            record.update(
                {k: row.get(k, "") for k in ("raw_hex", "codec", "original_text", "speaker", "scene", "notes")}
            )
            limit = row.get("byte_limit", "").strip()
            record["byte_limit"] = int(limit) if limit else None
            record.update(translation_draft=row[first_field], translation_final=row[final_field])
    if used != set(by_id):
        raise ToolkitError("unmatched legacy rows")
    return create(data, source_root)


def main() -> int:
    parser = ConfiguredParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--source-root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("migrate")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--controls", type=Path, required=True)
    p.add_argument("--source-root", type=Path, required=True)
    p.add_argument("--first-field", default="translation_draft")
    p.add_argument("--final-field", default="translation_final")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("export")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--controls", type=Path, required=True)
    p.add_argument("--csv-layout", choices=["full", "minimal"], default="full")
    p = sub.add_parser("import")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--csv-layout", choices=["full", "minimal"], default="full")
    p = sub.add_parser("verify")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--source-root", type=Path)
    args = configured_args(parser, "build-pc98-text-toolchain", "text_manifest.py")
    before: str | None = None
    try:
        if args.command == "create":
            if args.out.resolve() == args.input.resolve():
                raise ToolkitError("output must differ from input")
            result = create(read_json(args.input), args.source_root)
        elif args.command == "migrate":
            if args.out.resolve() in {args.manifest.resolve(), args.csv.resolve(), args.controls.resolve()}:
                raise ToolkitError("migration output must differ from legacy inputs")
            result = migrate(
                read_json(args.manifest),
                args.csv,
                read_json(args.controls),
                args.source_root,
                args.first_field,
                args.final_field,
            )
        elif args.command == "import":
            if args.out.resolve() == args.csv.resolve():
                raise ToolkitError("output must differ from CSV view")
            before = digest(args.manifest.read_bytes())
            result = import_view(load(args.manifest), args.csv, args.csv_layout)
        elif args.command == "export":
            paths = [args.manifest, args.csv, args.controls] + (
                [minimal_identity_path(args.csv)] if args.csv_layout == "minimal" else []
            )
            if len({p.resolve() for p in paths}) != len(paths):
                raise ToolkitError("manifest and views must be distinct paths")
            export_views(load(args.manifest), args.csv, args.controls, args.csv_layout)
            print("exported views")
            return 0
        else:
            load(args.manifest, args.source_root)
            print("manifest_valid=ok")
            return 0
        if args.command in ("create", "migrate") and any(
            args.out.resolve() == source_file(args.source_root, entry["file"]) for entry in result["files"]
        ):
            raise ToolkitError("output must differ from original game inputs")
        same = args.command == "import" and args.out.resolve() == args.manifest.resolve()
        atomic_json(
            args.out,
            result,
            expected=before if same else None,
            backup=same and not args.pc98_options.get("enable_project_vcs", False),
        )
        print(f"wrote {args.out}")
        return 0
    except CLI_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
