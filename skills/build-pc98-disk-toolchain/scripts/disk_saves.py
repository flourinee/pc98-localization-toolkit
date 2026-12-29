#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Extract declared FAT saves or migrate their return addresses into a new HDI/FDI."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
from typing import Any

from pc98_disk import SKILL, open_volume, publish, safe_relative, save_json
from disk_formats import read_image
from pc98_options import configured_args
from pc98_toolkit.io import CLI_ERRORS, digest, protect_inputs, read_json
from pc98_toolkit.saves import convert_save
from pc98_toolkit.static_op_spec import require


def disk_saves(
    image_path: Path,
    output: Path,
    *,
    saves: Sequence[str] = (),
    plan: Path | None = None,
    volume: dict[str, Any] | None = None,
    image_format: str = "auto",
    max_image_bytes: int = 512 * 1024 * 1024,
) -> dict[str, Any]:
    """Use FAT-selected data extents only. Preserve directory entries, allocation and slack."""
    volume = volume or {}
    image = read_image(image_path, image_format, max_image_bytes)
    source_hash = digest(image.raw)
    profile = None
    relocation: dict[str, Any] = {}
    report: dict[str, Any] = {"format": "pc98-disk-saves-v1", "image_sha256": source_hash, "saves": []}
    protected = [image_path]
    if plan is not None:
        require(not saves, "migration uses only the plan's save list")
        config = read_json(plan)
        require(isinstance(config, dict) and config.get("image_sha256") == source_hash, "disk identity mismatch")
        table = safe_relative(plan.parent, config["relocation"])
        protected.extend([plan, table])
        raw = table.read_bytes()
        require(config["map_sha256"] == digest(raw), "relocation map hash mismatch")
        relocation = json.loads(raw)
        report["map_sha256"] = digest(raw)
        profile = config["profile"]
        require(
            isinstance(profile, dict) and isinstance(relocation, dict), "expected a save profile and relocation report"
        )
        saves = config["saves"]
    protect_inputs(output, protected)
    require(not output.exists() and not output.is_symlink(), "use a new output directory")
    require(isinstance(saves, (tuple, list)) and bool(saves), "declare one or more save paths")
    fs = open_volume(image, **volume)
    report["volume"] = fs.region
    payloads: dict[str, bytes] = {}
    records: dict[str, bytes] = {}
    for path in saves:
        entry = fs.find(path)
        key = entry["id"]
        require(not entry["is_directory"] and key not in payloads, "directory or duplicate save slot")
        original = fs.contents(entry)
        converted = original if profile is None else convert_save(original, profile, relocation)
        require(len(converted) == len(original), "a fixed slot must not resize")
        payloads[key] = converted
        records[entry["path"]] = converted
        report["saves"].append(
            {
                "path": entry["path"],
                "extracted": f"saves/{key}.sav",
                "original_sha256": digest(original),
                "output_sha256": digest(converted),
            }
        )
        if profile is not None:
            for i, cluster in enumerate(entry["clusters"]):
                start = i * fs.cluster_bytes
                fs.write(fs.cluster_offset(cluster), converted[start : start + fs.cluster_bytes])

    def stage(folder: Path) -> None:
        (folder / "saves").mkdir()
        for name, data in payloads.items():
            (folder / "saves" / (name + ".sav")).write_bytes(data)
        if profile is not None:
            target = folder / ("migrated." + image.format)
            with target.open("xb") as handle:
                handle.write(image.header)
                handle.write(fs.data)
                handle.write(image.trailer)
            final = read_image(target, max_image_bytes=max_image_bytes)
            require(
                final.header == image.header and final.trailer == image.trailer and final.disk == fs.data,
                "staged image readback differs",
            )
            checked = open_volume(final, **volume)
            for name, data in records.items():
                require(checked.contents(checked.find(name)) == data, f"FAT readback differs: {name}")
            report.update(output=target.name, output_sha256=digest(final.raw), readback=True)
        report["ok"] = True
        save_json(folder / "disk-saves.json", report)

    publish(output, stage)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--save", dest="saves", action="append", default=[], help="extract a DOS short path, repeatable")
    mode.add_argument("--plan", type=Path, help="apply a hash-bound save migration plan")
    parser.add_argument("--partition-index", type=int)
    parser.add_argument("--partition-end-mode", default="auto")
    parser.add_argument("--volume-offset", type=int)
    parser.add_argument("--volume-size", type=int)
    parser.add_argument("--filename-encoding", default="cp932")
    parser.add_argument("--max-image-bytes", type=int, default=512 * 1024 * 1024)
    parser.add_argument("--image-format", choices=("auto", "hdi", "fdi"), default="auto")
    args = configured_args(parser, SKILL, "disk_saves.py", argv)
    try:
        selection = {
            key: vars(args)[key]
            for key in ("partition_index", "partition_end_mode", "volume_offset", "volume_size", "filename_encoding")
        }
        result = disk_saves(
            args.image,
            args.out_dir,
            saves=args.saves,
            plan=args.plan,
            volume=selection,
            image_format=args.image_format,
            max_image_bytes=args.max_image_bytes,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (*CLI_ERRORS, TypeError, LookupError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
