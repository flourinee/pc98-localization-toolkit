#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Create a reproducible, self-contained source ZIP and external SHA-256 file."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from bundle import ROOT, load_bundle, sha256, source_files, source_git, read_json
from validate import validate

def build(root, output, force=False, *, source_manifest=None):
    root, output = Path(root).resolve(), Path(output).resolve()
    git_state = source_git(root)
    if git_state and git_state['dirty']:
        raise ValueError('source release requires committed tracked files')
    files = source_files(root, source_manifest=source_manifest, require_manifest=True)
    check = validate(root, source_manifest=source_manifest)
    if not check["ok"]:
        raise ValueError("source validation failed: " + "; ".join(check["problems"]))
    data = load_bundle(root)
    base = data["name"] + "-" + data["version"]
    if output.is_relative_to(root) and output.relative_to(root).parts and output.relative_to(root).parts[0] not in {"dist", ".artifacts"}:
        raise ValueError("use dist/, .artifacts/ or an output directory outside the source tree")
    output.mkdir(parents=True, exist_ok=True)
    archive = output / (base + ".zip")
    sums = output / "SHA256SUMS"
    if not force and (archive.exists() or sums.exists()):
        raise FileExistsError("release output exists; choose a new directory or pass --force")
    blobs = {path.relative_to(root).as_posix(): path.read_bytes() for path in files}
    if git_state and source_git(root) != git_state:
        raise ValueError('source checkout changed during release collection')
    if not git_state:
        explicit = read_json(Path(source_manifest) if source_manifest else root / 'SOURCE_MANIFEST.json')
        for item in explicit['files']:
            content = blobs[item['path']]
            if len(content) != item['bytes'] or hashlib.sha256(content).hexdigest() != item['sha256']:
                raise ValueError('source changed during release collection: ' + item['path'])
        git_state = explicit.get('source_git')
    manifest = {
        "format": "pc98-toolkit-source-v1", "name": data["name"], "version": data["version"],
        "license": data["license"],
        "license_scope": "Original toolkit code; independent source components and third-party assets retain their own licenses.",
        "source_components": data.get("source_components", []),
        "source_git": git_state,
        "files": [{"path": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()} for name, content in sorted(blobs.items())],
    }
    blobs["SOURCE_MANIFEST.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    temporary = archive.with_suffix(".zip.tmp")
    if temporary.exists():
        raise FileExistsError(temporary)
    try:
        # Stored members avoid zlib-version-dependent bytes across supported interpreters.
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as bundle:
            for name, content in sorted(blobs.items()):
                entry = zipfile.ZipInfo(base + "/" + name, (1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                entry.compress_type = zipfile.ZIP_STORED
                bundle.writestr(entry, content)
        verify(temporary)
        temporary.replace(archive)
    finally:
        if temporary.exists():
            temporary.unlink()
    value = sha256(archive)
    sums.write_text(value + "  " + archive.name + "\n", encoding="ascii")
    return {"archive": str(archive), "sha256": value, "bytes": archive.stat().st_size, "files": len(blobs), "ok": True}

def verify(archive):
    from pathlib import PurePosixPath
    with zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        names = [member.filename for member in members]
        if len(names) != len(set(names)) or not names:
            raise ValueError("empty archive or duplicate members")
        roots = set()
        for member in members:
            name = PurePosixPath(member.filename)
            if name.is_absolute() or ".." in name.parts or "\\" in member.filename or len(name.parts) < 2:
                raise ValueError("unsafe archive member")
            if (member.external_attr >> 16) & 0o170000 != 0o100000:
                raise ValueError("archive contains a non-regular file")
            roots.add(name.parts[0])
        if len(roots) != 1:
            raise ValueError("archive must have one root directory")
        prefix = next(iter(roots)) + "/"
        manifest = json.loads(bundle.read(prefix + "SOURCE_MANIFEST.json"))
        if manifest.get("format") != "pc98-toolkit-source-v1":
            raise ValueError("unsupported source manifest")
        expected = {item["path"]: item for item in manifest["files"]}
        if len(expected) != len(manifest["files"]):
            raise ValueError("duplicate source manifest entry")
        if set(names) != {prefix + name for name in expected} | {prefix + "SOURCE_MANIFEST.json"}:
            raise ValueError("archive inventory differs from source manifest")
        for name, entry in expected.items():
            content = bundle.read(prefix + name)
            if len(content) != entry["bytes"] or hashlib.sha256(content).hexdigest() != entry["sha256"]:
                raise ValueError("source member mismatch: " + name)
        toolkit = json.loads(bundle.read(prefix + "toolkit.json"))
        if toolkit["version"] != manifest["version"] or toolkit["name"] != manifest["name"]:
            raise ValueError("release metadata mismatch")
        return {"ok": True, "version": manifest["version"], "files": len(names)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--force", action="store_true")
    parser.add_argument('--source-manifest', type=Path, help='Explicit hashed file inventory for a source tree without Git')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--verify-dir", type=Path)
    args = parser.parse_args()
    try:
        if args.verify_dir:
            folder = args.verify_dir.resolve()
            expected = {}
            for line in (folder / 'SHA256SUMS').read_text(encoding='ascii').splitlines():
                value, name = line.split('  ', 1)
                if Path(name).name != name or name in expected or not name.endswith('.zip'):
                    raise ValueError('unsafe/duplicate checksum entry')
                expected[name] = value
            if not expected or set(expected) != {p.name for p in folder.glob('*.zip')}:
                raise ValueError('release directory differs from SHA256SUMS')
            results = []
            for name, value in expected.items():
                if sha256(folder / name) != value:
                    raise ValueError('finished ZIP checksum mismatch')
                results.append(verify(folder / name))
            report = {'ok': True, 'archives': results}
        else:
            report = verify(args.verify) if args.verify else build(args.root, args.out, args.force, source_manifest=args.source_manifest)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        parser.error(str(error))

if __name__ == "__main__":
    raise SystemExit(main())
