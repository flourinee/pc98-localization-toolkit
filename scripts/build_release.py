#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Create a reproducible, self-contained source ZIP and external SHA-256 file."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from bundle import ROOT, git_command, read_json, sha256, source_files, source_git
from pc98_toolkit.io import publish_directory
from validate import validate


def build(root, output, force=False, *, source_manifest=None):
    root, output = Path(root).resolve(), Path(output).resolve()
    git_state = source_git(root)
    if git_state and git_state["dirty"]:
        raise ValueError("source release requires committed tracked files")
    files = source_files(root, source_manifest=source_manifest, require_manifest=True)
    check = validate(root, source_manifest=source_manifest)
    if not check["ok"]:
        raise ValueError("source validation failed: " + "; ".join(check["problems"]))
    blobs = {path.relative_to(root).as_posix(): path.read_bytes() for path in files}
    if git_state:
        tree = git_command(root, "ls-tree", "-rz", git_state["revision"]).stdout
        expected = {}
        gitlinks = {}
        for record in tree.split(b"\0")[:-1]:
            header, path_bytes = record.split(b"\t", 1)
            _, kind, oid = header.split()
            if kind == b"blob":
                expected[path_bytes.decode("utf-8")] = oid.decode("ascii")
            elif kind == b"commit":
                gitlinks[path_bytes.decode("utf-8")] = oid.decode("ascii")
        algorithm = "sha1" if len(git_state["revision"]) == 40 else "sha256"
        actual = {
            name: hashlib.new(algorithm, f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
            for name, raw in blobs.items()
        }
        if actual != expected:
            raise ValueError("source bytes differ from selected Git commit")
    else:
        explicit = read_json(Path(source_manifest) if source_manifest else root / "SOURCE_MANIFEST.json")
        if {item["path"]: item["sha256"] for item in explicit["files"]} != {
            name: hashlib.sha256(raw).hexdigest() for name, raw in blobs.items()
        }:
            raise ValueError("source bytes differ from explicit inventory")
        git_state = explicit.get("source_git")
        gitlinks = explicit.get("gitlinks", {})
    data = json.loads(blobs["toolkit.json"])
    base = data["name"] + "-" + data["version"]
    if (
        output.is_relative_to(root)
        and output.relative_to(root).parts
        and output.relative_to(root).parts[0] not in {"dist", ".artifacts"}
    ):
        raise ValueError("use dist/, .artifacts/ or an output directory outside the source tree")
    output.mkdir(parents=True, exist_ok=True)
    archive = output / (base + ".zip")
    sums = output / "SHA256SUMS"
    if not force and (archive.exists() or sums.exists()):
        raise FileExistsError("release output exists; choose a new directory or pass --force")
    manifest = {
        "format": "pc98-toolkit-source-v1",
        "name": data["name"],
        "version": data["version"],
        "license": data["license"],
        "source_components": data.get("source_components", []),
        "source_git": git_state,
        "files": [
            {"path": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
            for name, content in sorted(blobs.items())
        ],
    }
    if gitlinks:
        manifest["gitlinks"] = gitlinks
    blobs["SOURCE_MANIFEST.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with tempfile.TemporaryDirectory(prefix=".pc98-release-", dir=output) as temporary:
        staged = Path(temporary)
        with zipfile.ZipFile(staged / archive.name, "w", compression=zipfile.ZIP_STORED) as bundle:
            for name, content in sorted(blobs.items()):
                entry = zipfile.ZipInfo(base + "/" + name, (1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                entry.compress_type = zipfile.ZIP_STORED
                bundle.writestr(entry, content)
        value = sha256(staged / archive.name)
        size = (staged / archive.name).stat().st_size
        (staged / sums.name).write_text(value + "  " + archive.name + "\n", encoding="ascii", newline="\n")
        publish_directory(staged, output, replace=force)
    return {"archive": str(archive), "sha256": value, "bytes": size, "files": len(blobs), "ok": True}


def verify(archive):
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
    parser.add_argument(
        "--source-manifest", type=Path, help="Explicit hashed file inventory for a source tree without Git"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--verify-dir", type=Path)
    args = parser.parse_args()
    try:
        if args.verify_dir:
            folder = args.verify_dir.resolve()
            expected = {}
            for line in (folder / "SHA256SUMS").read_text(encoding="ascii").splitlines():
                value, name = line.split("  ", 1)
                if Path(name).name != name or name in expected or not name.endswith(".zip"):
                    raise ValueError("unsafe/duplicate checksum entry")
                expected[name] = value
            if not expected or set(expected) != {p.name for p in folder.glob("*.zip")}:
                raise ValueError("release directory differs from SHA256SUMS")
            results = []
            for name, value in expected.items():
                if sha256(folder / name) != value:
                    raise ValueError("finished ZIP checksum mismatch")
                results.append(verify(folder / name))
            report = {"ok": True, "archives": results}
        else:
            report = (
                verify(args.verify)
                if args.verify
                else build(args.root, args.out, args.force, source_manifest=args.source_manifest)
            )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, zipfile.BadZipFile) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
