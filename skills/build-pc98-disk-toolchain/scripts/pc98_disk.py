#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Inspect, split, extract and rebuild existing linear PC-98 HDI/FDI images."""
import argparse
import json
from pathlib import Path, PureWindowsPath
import sys
import tempfile

from disk_formats import DiskError, parse_image, read_image, partitions, select_volume, sha
from fat_volume import FatVolume, components
from hdi_growth import allocation_requirements, grow_to_fit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args, read_json

SKILL = "build-pc98-disk-toolchain"


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def safe_relative(root, name):
    if not isinstance(name, str) or "\\" in name or PureWindowsPath(name).drive:
        raise DiskError("workspace paths must be relative POSIX paths")
    parts = name.split("/")
    if not parts or any(p in ("", ".", "..") or ":" in p for p in parts):
        raise DiskError("unsafe workspace path")
    root = Path(root).resolve()
    candidate = root.joinpath(*parts)
    if not candidate.resolve().is_relative_to(root):
        raise DiskError("workspace path leaves its root")
    for path in [candidate, *candidate.parents]:
        if path == root:
            break
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise DiskError("linked workspace files/directories are unsupported")
    return candidate


def host_path(record, layout):
    if layout == "ids":
        return None if record["is_directory"] else "files/" + record["id"] + ".bin"
    if layout != "tree":
        raise DiskError("unknown export layout")
    reserved = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
    for part in components(record["path"]):
        if part != part.strip(" .") or part.split(".")[0].casefold() in reserved:
            raise DiskError("DOS name cannot safely become a host path; choose export_layout=ids")
    return "files/" + record["path"]


def open_volume(image, *, partition_index=None, partition_end_mode="auto", volume_offset=None, volume_size=None, filename_encoding="cp932"):
    region = select_volume(image, partition_index, partition_end_mode, volume_offset, volume_size)
    return FatVolume(image.disk, region, filename_encoding)


def workspace_manifest(image, fs, layout):
    records = fs.records()
    seen = set()
    for entry in records:
        entry["exported_path"] = host_path(entry, layout)
        if entry["exported_path"] is not None:
            folded = entry["exported_path"].casefold()
            if folded in seen:
                raise DiskError("host-path collision; use stable-ID exports")
            seen.add(folded)
    return {"format": "pc98-fat-workspace-v1", "source": image.info(), "volume": fs.region,
            "filesystem": fs.info(), "export_layout": layout, "entries": records}


def publish(out_dir, write):
    out_dir = Path(out_dir).resolve()
    if out_dir.exists():
        raise FileExistsError("use a fresh output directory")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pc98-disk-", dir=out_dir.parent) as temp:
        staged = Path(temp) / "output"; staged.mkdir()
        write(staged)
        staged.rename(out_dir)


def extract(image, fs, out_dir, layout="tree"):
    manifest = workspace_manifest(image, fs, layout)
    by_id = {e["id"]: e for e in fs.entries.values()}
    def write(folder):
        (folder / "files").mkdir()
        for record in manifest["entries"]:
            name = record["exported_path"]
            if name is None:
                continue
            path = safe_relative(folder, name)
            if record["is_directory"]:
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(fs.contents(by_id[record["id"]]))
        save_json(folder / "manifest.json", manifest)
        save_json(folder / "changes.json", {"format": "pc98-fat-changes-v1", "source_sha256": sha(image.raw), "mkdir": [], "add": [], "delete": []})
    publish(out_dir, write)
    return {"ok": True, "source_sha256": sha(image.raw), "filesystem": fs.info(), "workspace": str(Path(out_dir).resolve())}


def container_manifest(image):
    return {"format": "pc98-disk-container-v1", "source": image.info(), "parts": ["header.bin", "disk.bin", "trailer.bin"]}


def split(image, out_dir):
    def write(folder):
        for name, data in (("header.bin", image.header), ("disk.bin", image.disk), ("trailer.bin", image.trailer)):
            (folder / name).write_bytes(data)
        save_json(folder / "manifest.json", container_manifest(image))
    publish(out_dir, write)
    return {"ok": True, "source": image.info(), "scope": "container parts only; these are not extracted game files"}


def emit_image(out_dir, image, rebuilt, report, container=None):
    parse_image(rebuilt, image.format)
    container = container or image
    if len(rebuilt) != len(container.raw) or rebuilt[:container.header_size] != container.header or rebuilt[container.header_size + container.disk_size:] != container.trailer:
        raise DiskError("container geometry/header/trailer unexpectedly changed")
    report.update(source_sha256=sha(image.raw), output_sha256=sha(rebuilt), output_bytes=len(rebuilt),
                  no_edit_identity=rebuilt == image.raw, native_boot_verified=False)
    def write(folder):
        (folder / ("rebuilt." + image.format)).write_bytes(rebuilt)
        save_json(folder / "report.json", report)
    publish(out_dir, write)
    return report


def join(image, workspace, out_dir, no_edit=False):
    workspace = Path(workspace).resolve()
    if read_json(safe_relative(workspace, "manifest.json")) != container_manifest(image):
        raise DiskError("container manifest/source identity differs")
    header = safe_relative(workspace, "header.bin").read_bytes()
    disk = safe_relative(workspace, "disk.bin").read_bytes()
    trailer = safe_relative(workspace, "trailer.bin").read_bytes()
    if header != image.header or trailer != image.trailer or len(disk) != image.disk_size:
        raise DiskError("container parts changed size/header/trailer")
    rebuilt = header + disk + trailer
    if no_edit and rebuilt != image.raw:
        raise DiskError("no-edit container identity failed")
    return emit_image(out_dir, image, rebuilt, {"ok": True, "operation": "join", "scope": "container identity/geometry only; filesystem and native behavior not verified"})


def read_changes(path, image):
    empty = {"mkdir": [], "add": [], "delete": []}
    if path is None:
        return empty
    data = read_json(path)
    if not isinstance(data, dict) or data.get("format") != "pc98-fat-changes-v1" or set(data) - {"format", "source_sha256", *empty}:
        raise DiskError("invalid pc98-fat-changes-v1")
    if data.get("source_sha256") != sha(image.raw):
        raise DiskError("change plan source hash mismatch")
    result = {k: data.get(k, []) for k in empty}
    if any(not isinstance(v, list) for v in result.values()):
        raise DiskError("change lists must be arrays")
    names = []
    for name in result["mkdir"] + result["delete"]:
        names.append(tuple(p.casefold() for p in components(name)))
    for item in result["add"]:
        if not isinstance(item, dict) or set(item) != {"path", "source"}:
            raise DiskError("addition requires exactly path/source")
        names.append(tuple(p.casefold() for p in components(item["path"])))
        safe_relative(Path(path).parent, item["source"])
    if len(names) != len(set(names)):
        raise DiskError("duplicate/conflicting change-plan targets")
    return result


def untouched_equal(before, after, ranges):
    end = 0
    for start, stop in sorted(ranges):
        if start > end and before[end:start] != after[end:start]:
            return False
        end = max(end, stop)
    return before[end:] == after[end:]


def pack(image, fs, workspace, out_dir, *, changes=None, allocation_policy="preserve-chain", allow_structure_changes=False,
         no_edit=False, capacity_policy="fixed", max_image_bytes=512 * 1024 * 1024):
    if capacity_policy not in ("fixed", "grow-hdi"):
        raise DiskError("unknown capacity policy")
    if capacity_policy == "grow-hdi" and (image.format != "hdi" or allocation_policy != "resize-chain"):
        raise DiskError("grow-hdi requires an HDI image and allocation_policy=resize-chain")
    if capacity_policy == "grow-hdi" and (type(max_image_bytes) is not int or max_image_bytes < len(image.raw)):
        raise DiskError("base image exceeds max_image_bytes")
    workspace = Path(workspace).resolve()
    if Path(out_dir).resolve().is_relative_to(workspace / "files"):
        raise DiskError("output must stay outside exported input files")
    stored = read_json(safe_relative(workspace, "manifest.json"))
    if not isinstance(stored, dict):
        raise DiskError("expected a FAT workspace manifest")
    expected = workspace_manifest(image, fs, stored.get("export_layout"))
    if stored != expected:
        raise DiskError("workspace/source/volume identity differs; re-extract or use the original confirmed selection")
    plan = read_changes(changes, image)
    if any(plan.values()) and not allow_structure_changes:
        raise DiskError("directory changes require allow_structure_changes=true")
    deleted = {tuple(p.casefold() for p in components(name)) for name in plan["delete"]}
    before_files = {key: fs.contents(e) for key, e in fs.entries.items() if not e["is_directory"]}
    wanted_dirs = set(fs.directories) | {tuple(p.casefold() for p in components(name)) for name in plan["mkdir"]}
    wanted = dict(before_files)
    replacements = []
    permitted_host_files = set()
    for record in stored["entries"]:
        if record["is_directory"]:
            continue
        path = safe_relative(workspace, record["exported_path"])
        permitted_host_files.add(path.resolve())
        key = tuple(p.casefold() for p in components(record["path"]))
        if key in deleted:
            continue
        if not path.is_file():
            raise DiskError("missing exported file; deletion must be declared explicitly")
        content = path.read_bytes()
        wanted[key] = content
        if content != before_files[key]:
            replacements.append((record["path"], content))
    additions = []
    for item in plan["add"]:
        path = safe_relative(Path(changes).parent, item["source"])
        if not path.is_file():
            raise DiskError("addition source must be a regular file")
        content = path.read_bytes()
        key = tuple(p.casefold() for p in components(item["path"]))
        if key in wanted or key in fs.entries:
            raise DiskError("addition targets an existing file/directory")
        wanted[key] = content
        additions.append((item["path"], content))
        permitted_host_files.add(path.resolve())
    files_root = safe_relative(workspace, "files")
    for path in files_root.rglob("*"):
        safe_relative(workspace, path.relative_to(workspace).as_posix())
        if path.is_file() and path.resolve() not in permitted_host_files:
            raise DiskError("unlisted workspace file; declare additions in the change plan")
    if no_edit and (replacements or any(plan.values())):
        raise DiskError("no-edit operation has content or directory changes")
    container = image
    growth = {"changed": False}
    if capacity_policy == "grow-hdi":
        requirements = allocation_requirements(fs, replacements, additions, plan["mkdir"], plan["delete"])
        growth["requirements"] = requirements
        expanded = grow_to_fit(image, fs, requirements, max_image_bytes)
        if expanded:
            container, fs, growth = expanded
    # Work on a fresh volume so a rejected plan cannot contaminate a caller's next attempt.
    fs = FatVolume(container.disk, fs.region, fs.encoding)
    if allocation_policy == "resize-chain":
        # Reclaim requested shrinkage before growing another file on an otherwise full volume.
        replacements.sort(key=lambda item: (len(item[1]) + fs.cluster_bytes - 1) // fs.cluster_bytes > len(fs.find(item[0])["clusters"]))
    for name in plan["delete"]:
        key = tuple(p.casefold() for p in components(name))
        fs.delete(name); wanted.pop(key)
    for name, content in replacements:
        fs.replace(name, content, allocation_policy)
    for name in sorted(plan["mkdir"], key=lambda p: (len(components(p)), p.casefold())):
        fs.add(name, directory=True)
    for name, content in sorted(additions, key=lambda item: item[0].casefold()):
        fs.add(name, content)
    verified = FatVolume(fs.data, fs.region, fs.encoding)
    actual = {key: verified.contents(e) for key, e in verified.entries.items() if not e["is_directory"]}
    if actual != wanted:
        raise DiskError("rebuilt filesystem/file readback differs from the requested files")
    if set(verified.directories) != wanted_dirs:
        raise DiskError("rebuilt directory set differs from the explicit request")
    if not untouched_equal(container.disk, fs.data, fs.writes):
        raise DiskError("bytes outside declared FAT/data/directory writes changed")
    rebuilt = container.header + bytes(fs.data) + container.trailer
    if no_edit and rebuilt != image.raw:
        raise DiskError("no-edit filesystem rebuild is not byte-identical")
    report = {"ok": True, "operation": "pack", "filesystem": verified.info(), "volume": fs.region,
              "replaced": [name for name, _ in replacements], "added": [name for name, _ in additions],
              "deleted": plan["delete"], "created_directories": plan["mkdir"], "allocation_policy": allocation_policy,
              "capacity_policy": capacity_policy, "growth": growth,
              "preservation_mode": "declared-layout-relocations" if growth["changed"] else "absolute-offsets",
              "unrelated_bytes_preserved": True, "scope": "FAT12/16 structure, file readback and untouched-byte preservation; native boot/loader behavior requires separate evidence"}
    return emit_image(out_dir, image, rebuilt, report, container)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("inspect", "split", "join", "list", "extract", "pack", "verify"):
        p = sub.add_parser(command)
        p.add_argument("--image", type=Path, required=True, help="Immutable base image")
        p.add_argument("--image-format", choices=["auto", "hdi", "fdi"], default="auto")
        p.add_argument("--max-image-bytes", type=int, default=512 * 1024 * 1024)
        if command in ("split", "join", "extract", "pack"):
            p.add_argument("--out-dir", type=Path, required=True)
        if command in ("join", "pack"):
            p.add_argument("--workspace", type=Path, required=True)
            p.add_argument("--no-edit", action="store_true")
        if command in ("list", "extract", "pack", "verify"):
            p.add_argument("--partition-index", type=int)
            p.add_argument("--partition-end-mode", choices=["auto", "chs-inclusive", "cylinder-inclusive", "cylinder-exclusive"], default="auto")
            p.add_argument("--volume-offset", type=int)
            p.add_argument("--volume-size", type=int)
            p.add_argument("--filename-encoding", default="cp932")
        if command == "extract":
            p.add_argument("--export-layout", choices=["tree", "ids"], default="tree")
        if command == "pack":
            p.add_argument("--changes", type=Path)
            p.add_argument("--allocation-policy", choices=["preserve-chain", "resize-chain"], default="preserve-chain")
            p.add_argument("--capacity-policy", choices=["fixed", "grow-hdi"], default="fixed")
            p.add_argument("--allow-structure-changes", action=argparse.BooleanOptionalAction, default=False)
    args = configured_args(parser, SKILL, "pc98_disk.py")
    try:
        image = read_image(args.image, args.image_format, args.max_image_bytes)
        if args.command == "inspect":
            report = {"ok": True, "container": image.info(), "ipl1_partitions": partitions(image), "filesystem_verified": False}
        elif args.command == "split":
            report = split(image, args.out_dir)
        elif args.command == "join":
            report = join(image, args.workspace, args.out_dir, args.no_edit)
        else:
            fs = open_volume(image, partition_index=args.partition_index, partition_end_mode=args.partition_end_mode,
                             volume_offset=args.volume_offset, volume_size=args.volume_size, filename_encoding=args.filename_encoding)
            if args.command == "extract":
                report = extract(image, fs, args.out_dir, args.export_layout)
            elif args.command == "pack":
                report = pack(image, fs, args.workspace, args.out_dir, changes=args.changes, allocation_policy=args.allocation_policy,
                              allow_structure_changes=args.allow_structure_changes, no_edit=args.no_edit,
                              capacity_policy=args.capacity_policy, max_image_bytes=args.max_image_bytes)
            else:
                report = {"ok": True, "source": image.info(), "volume": fs.region, "filesystem": fs.info(),
                          "native_boot_verified": False, "scope": "referenced FAT chains/directories and mirrored FATs; unreferenced allocations are preserved and reported"}
                if args.command == "list":
                    report["entries"] = fs.records()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (DiskError, OSError, ValueError, KeyError, TypeError, LookupError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
