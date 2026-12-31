#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Inspect Windows NE resources, scan text candidates and audit declared patches offline."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from ne_audit import audit_patch, audit_relocations, load_patch_manifest
from ne_format import NEError, NEImage, identify, sha
from ne_scan import scan_native_strings
from ne_strings import export_strings, rebuild_strings

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.io import CLI_ERRORS, atomic_write, publish_directory


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_output(path, data, protected=()):
    path = Path(path)
    if path.resolve() in {Path(p).resolve() for p in protected}:
        raise NEError("output cannot overwrite an input file")
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, data)


def bounded_read(path, maximum):
    size = path.stat().st_size
    if maximum < 64 or size > maximum:
        raise NEError("input exceeds the selected file-size bound")
    return path.read_bytes()


def main():
    parser = ConfiguredParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in (
        "inspect",
        "extract-resources",
        "export-strings",
        "rebuild-strings",
        "scan-native-strings",
        "audit-relocations",
        "audit-patch",
    ):
        p = sub.add_parser(name)
        p.add_argument("--input", type=Path, required=True)
        p.add_argument("--max-file-bytes", type=int, default=67108864)
        if name == "extract-resources":
            p.add_argument("--out-dir", type=Path, required=True)
        else:
            p.add_argument("--output", type=Path, required=True)
        if name in ("export-strings", "scan-native-strings"):
            p.add_argument("--encoding")
        if name == "scan-native-strings":
            p.add_argument("--min-chars", type=int, default=2)
            p.add_argument("--max-candidates", type=int, default=100000)
        if name == "audit-patch":
            p.add_argument("--patched", type=Path, required=True)
            p.add_argument("--manifest", type=Path, required=True)
        if name == "rebuild-strings":
            p.add_argument("--manifest", type=Path, required=True)
            p.add_argument("--target-encoding")
            p.add_argument("--allocation", choices=("in-place", "append"), default="in-place")
    a = configured_args(parser, "build-pc98-ne-toolchain", "ne_tool.py")
    try:
        data = bounded_read(a.input, a.max_file_bytes)
        identity = identify(data)
        if a.command == "inspect":
            report = NEImage(data).info() if identity["kind"] == "ne" else identity
            write_output(a.output, json_bytes(report), [a.input])
            print(json.dumps({"kind": identity["kind"], "output": str(a.output)}))
            return 0
        image = NEImage(data)
        if not image.windows:
            raise NEError("resource operations require a Windows NE target, not OS/2/unknown NE")
        if a.command in ("scan-native-strings", "audit-relocations", "audit-patch"):
            inputs = [a.input]
            if a.command == "scan-native-strings":
                report = scan_native_strings(image, a.encoding, a.min_chars, a.max_candidates)
                successful = report["scan_completed"]
            elif a.command == "audit-relocations":
                report = audit_relocations(image)
                successful = report["ok"]
            else:
                patched = bounded_read(a.patched, a.max_file_bytes)
                raw_manifest = bounded_read(a.manifest, a.max_file_bytes)
                inputs += [a.patched, a.manifest]
                manifest = load_patch_manifest(raw_manifest.decode("utf-8-sig"))
                report = audit_patch(image, NEImage(patched), manifest)
                report["manifest_file_sha256"] = sha(raw_manifest)
                successful = report["ok"]
            write_output(a.output, json_bytes(report), inputs)
            print(
                json.dumps(
                    {
                        "command": a.command,
                        "output": str(a.output),
                        "scan_completed" if a.command == "scan-native-strings" else "ok": successful,
                    }
                )
            )
            return 0 if successful else 1
        elif a.command == "export-strings":
            doc = export_strings(image, a.encoding)
            write_output(a.output, json_bytes(doc), [a.input])
            print(json.dumps({"strings": len(doc["rows"]), "output": str(a.output)}))
        elif a.command == "extract-resources":
            output = a.out_dir.resolve()
            if output == a.input.resolve() or a.input.resolve().is_relative_to(output):
                raise NEError("out_dir cannot overwrite input")
            output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".ne-export-", dir=output.parent) as temp:
                stage = Path(temp) / "resources"
                stage.mkdir()
                records = []
                for i, r in enumerate(image.resources):
                    name = f"resource-{i:05d}.bin"
                    (stage / name).write_bytes(image.payload(r))
                    records.append({**r, "exported_path": name})
                (stage / "manifest.json").write_bytes(
                    json_bytes(
                        {
                            "format": "pc98-ne-resources-v1",
                            "source_sha256": sha(data),
                            "source_bytes": len(data),
                            "resources": records,
                        }
                    )
                )
                publish_directory(stage, output)
            print(json.dumps({"resources": len(records), "out_dir": str(output)}))
        else:
            manifest = json.loads(a.manifest.read_text(encoding="utf-8-sig"))
            rebuilt, report = rebuild_strings(image, manifest, a.target_encoding, a.allocation)
            report_path = a.output.with_name(a.output.name + ".report.json")
            protected = {a.input.resolve(), a.manifest.resolve()}
            if protected.intersection((a.output.resolve(), report_path.resolve())):
                raise NEError("output/report must differ from input files")
            a.output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".ne-build-", dir=a.output.parent) as temp:
                stage = Path(temp)
                (stage / a.output.name).write_bytes(rebuilt)
                (stage / report_path.name).write_bytes(json_bytes(report))
                publish_directory(stage, a.output.parent, replace=True)
            print(json.dumps(report))
        return 0
    except CLI_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
