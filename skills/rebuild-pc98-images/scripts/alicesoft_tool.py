# SPDX-License-Identifier: GPL-2.0-only
"""Inspect, export or replace one physical AliceSoft resource. Never use embedded paths."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args
from pc98_toolkit.errors import require
from pc98_toolkit.formats.archives import Archive, read_ald, read_dri
from pc98_toolkit.formats.pms import decode_pms, _encode_template as encode_pms
from pc98_toolkit.formats.qnt import decode_qnt, _encode_template as encode_qnt
from pc98_toolkit.formats.vsp import decode_vsp, _encode_template as encode_vsp
from pc98_toolkit.formats.zl import decode_zl, encode_zl
from pc98_toolkit.io import CLI_ERRORS, atomic_write, digest, json_bytes, protect_inputs, publish, read_json

DECODERS = {"vsp": decode_vsp, "pms": decode_pms, "qnt": decode_qnt}
ENCODERS = {"vsp": encode_vsp, "pms": encode_pms, "qnt": encode_qnt}


def process(args: argparse.Namespace) -> dict[str, Any]:
    require(bool(args.replace) == bool(args.out), "--replace and --out must be used together")
    raw: bytes = args.source.read_bytes()

    def archive(data: bytes) -> Archive:
        if args.archive == "ald":
            return read_ald(data, disk=args.disk, allow_empty_table=args.allow_empty_table)
        return read_dri(data, allow_empty_table=args.allow_empty_table)

    summary: dict[str, Any] = dict(archive=args.archive, index=args.index, format=args.format, sha256=digest(raw))
    if args.archive:
        source = archive(raw)
        if args.index is None:
            require(not args.export and not args.replace, "select --index for export or replacement")
            return {**summary, "entries": len(source.entries)}
        require(0 <= args.index < len(source.entries), "invalid physical index")
        raw = source.payload(args.index) if args.format == "raw" else source.resource(args.index)
    else:
        require(args.index is None, "--index requires --archive")

    kind = args.format
    if kind in DECODERS:
        image = DECODERS[kind](raw)
        summary.update(width=image.width, height=image.height, x=image.x, y=image.y, depth=image.depth, bank=image.bank)
        files = {name + ".bin": data for name in ("pixels", "palette", "alpha") if (data := getattr(image, name))}
    elif kind == "zl":
        files = {"image.bmp": decode_zl(raw)}
    else:
        files = {"payload.bin": raw}
    summary["files"] = {k: len(v) for k, v in files.items()}
    if args.export:
        protect_inputs(args.export, [args.source])
        publish(args.export, {**files, "info.json": json_bytes(summary)})
    if args.replace:
        protect_inputs(args.out, [args.source, args.replace])
        require(not args.out.resolve().is_relative_to(args.replace.resolve()), "output inside edited resource")
        require(read_json(args.replace / "info.json") == summary, "resource metadata or source mismatch")
        edits = {k: (args.replace / k).read_bytes() for k in files}
        if kind in DECODERS:
            edited = replace(image, **{k[:-4]: v for k, v in edits.items()})
            result = ENCODERS[kind](edited, raw, image)
            require(DECODERS[kind](result) == edited, "raster verification failed")
        elif kind == "zl":
            result = encode_zl(edits["image.bmp"], template=raw)
            require(decode_zl(result) == edits["image.bmp"], "BMP verification failed")
        else:
            result = edits["payload.bin"]
        if args.archive:
            rebuilt = source.rebuild({args.index: result})
            stored = archive(rebuilt).payload(args.index)
            require(stored == (result if source.ald else result + bytes(-len(result) % 256)), "entry verification failed")
            result = rebuilt
        atomic_write(args.out, result, overwrite=False)
        summary["result_sha256"] = digest(result)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--archive", choices=("dri", "ald"))
    parser.add_argument("--index", type=int)
    parser.add_argument("--disk", type=int, default=1)
    parser.add_argument("--allow-empty-table", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--format", choices=("raw", "zl", *DECODERS), default="raw")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--export", type=Path)
    action.add_argument("--replace", type=Path)
    parser.add_argument("--out", type=Path)
    args = configured_args(parser, "rebuild-pc98-images", "alicesoft_tool.py")
    try:
        print(json.dumps(process(args), ensure_ascii=False))
    except CLI_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
