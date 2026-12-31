# SPDX-License-Identifier: GPL-2.0-only
"""Deterministic, redistributable inputs. Never open a project or call the installed backend."""

from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path

from pc98_toolkit.cd_image import build_iso
from pc98_toolkit.formats import pms, qnt, vsp
from pc98_toolkit.formats.raster import Raster
from pc98_toolkit.io import digest, json_bytes

SEED = 98
PRODUCTION = "build-pc98-release/scripts/production.py"
ALICE = "rebuild-pc98-images/scripts/alicesoft_tool.py"
COMPARE = "debug-pc98-dosbox-x/scripts/compare_binary_regions.py"
NE = "build-pc98-ne-toolchain/scripts/ne_tool.py"


def track(count: int, start: int, origin: str) -> tuple[bytes, str, bytes]:
    from test_disc_v4 import mode_one

    data = random.Random(SEED).randbytes((count - 21) * 2048)
    iso = build_iso({"TEST.DAT": data}, lbn_base=start if origin == "disc" else 0)
    assert len(iso) == count * 2048
    header = 'FILE "raw" BINARY\n'
    if start:
        header += " TRACK 01 AUDIO\n INDEX 01 00:00:00\n"
    sheet = header + f" TRACK {2 if start else 1:02} MODE1/2352\n INDEX 01 00:00:{start:02}"
    raw = bytes(2352 * start) + b"".join(mode_one(start + i, iso[i * 2048 : (i + 1) * 2048]) for i in range(count))
    return raw, sheet, bytes((start + count) * 96)


def raster(kind: str, width: int, pattern: str) -> Raster:
    height = width * 5 // 8
    depth = {"vsp": 4, "pms8": 8, "pms16": 16, "qnt": 24}[kind]
    n = width * height
    stride = max(1, depth // 8)
    rng = random.Random(SEED)
    pixels = rng.randbytes(n * stride)
    if pattern == "flat":
        pixels = bytes([7]) * len(pixels)
    if pattern == "stripe":
        pixels = b"".join(bytes([i % 16]) * (width * stride) for i in range(height))
    if depth == 4:
        pixels = bytes(x & 15 for x in pixels)
    mask = rng.randbytes(n) if pattern == "alpha" or depth == 16 else b""
    return Raster(width, height, depth, pixels, palette=bytes({4: 48, 8: 768}.get(depth, 0)), alpha=mask)


def image_files(folder: Path, kind: str, width: int, pattern: str) -> tuple[str, bytes]:
    fmt = "pms" if kind.startswith("pms") else kind
    image = raster(kind, width, pattern)
    encode = {"qnt": qnt.encode_qnt, "vsp": vsp.encode_vsp, "pms": pms.encode_pms}[fmt]
    raw = encode(image)
    (folder / "source").write_bytes(raw)
    for name in ("original", "edited"):
        target = folder / name
        target.mkdir()
        value = image if name == "original" else replace(image, pixels=bytes([image.pixels[0] ^ 1]) + image.pixels[1:])
        files = {k + ".bin": data for k in ("pixels", "palette", "alpha") if (data := getattr(value, k))}
        for filename, data in files.items():
            (target / filename).write_bytes(data)
        (target / "info.json").write_bytes(
            json_bytes(
                dict(
                    archive=None,
                    index=None,
                    format=fmt,
                    sha256=digest(raw),
                    width=image.width,
                    height=image.height,
                    x=0,
                    y=0,
                    depth=image.depth,
                    bank=0,
                    files={k: len(v) for k, v in files.items()},
                )
            )
        )
    return fmt, raw


def pages(folder: Path, concentrated: bool, edited: bool, count: int = 1024) -> None:
    from test_manifest_targets import ManifestBuild

    from pc98_toolkit.page_graph import read_pages
    from pc98_toolkit.static_adapter import SpecAdapter
    from pc98_toolkit.static_op_spec import load_spec
    from pc98_toolkit.static_vm import token_record

    fixture = ManifestBuild()
    fixture.setUp()
    try:
        for name in ("spec.json", "map.json", "evidence.md"):
            (folder / name).write_bytes((fixture.root / name).read_bytes())
        adapter = SpecAdapter(load_spec(folder / "spec.json"))
        streams = {f"P{i}": b"A" + b"\x21\x00\x00" * (count - 2) + b"\x22" for i in range(8)}
        links = {f"P{i}:call:{j}": f"P{0 if concentrated else j % 8}" for i in range(8) for j in range(count - 2)}
        _, layouts, _ = read_pages(adapter, streams, links)
        files = []
        (folder / "src").mkdir()
        for name, raw in streams.items():
            (folder / "src" / name).write_bytes(raw)
            records = [token_record(t) for t in layouts[name]]
            records[0].update(
                scope="editable",
                notes="",
                translation_draft="",
                translation_final="汉汉" if edited and name == "P0" else "A",
            )
            files.append(dict(file=name, size=len(raw), sha256=digest(raw), records=records))
        (folder / "text.json").write_bytes(json_bytes(dict(fixture.master, files=files)))
        target = dict(
            spec="spec.json", font_map="map.json", links=links, capacities={k: len(v) + 8 for k, v in streams.items()}
        )
        (folder / "plan").write_bytes(
            json_bytes(dict(manifest="text.json", source_root="src", targets={"dos": target}))
        )
    finally:
        fixture.doCleanups()


def save(folder: Path, count: int) -> None:
    from test_relocation import DATA, SPEC, SpecAdapter, load_spec, relocate

    _, table = relocate(SpecAdapter(load_spec(SPEC)), DATA, {7: "LONG"})
    mapping = json_bytes(table)
    (folder / "map").write_bytes(mapping)
    data = b"A" + b"\x0c\0" * count
    (folder / "slot").write_bytes(data)
    profile = dict(
        header="41",
        size=len(data),
        fields=[dict(pointer=dict(offset=1 + 2 * i, width=2)) for i in range(count)],
        source_sha256=table["source_sha256"],
        output_sha256=table["output_sha256"],
    )
    (folder / "plan").write_bytes(
        json_bytes(dict(saves=["slot"], profile=profile, relocation="map", map_sha256=digest(mapping)))
    )


def prepare(folder: Path, case: str) -> tuple[list[str], int]:
    parts = case.split("-")
    task = parts[0]
    if task == "disc":
        raw, sheet, sub = track(int(parts[1]), int(parts[2]), parts[3])
        (folder / "raw").write_bytes(raw)
        (folder / "sheet").write_bytes(sheet.encode())
        (folder / "sub").write_bytes(sub)
        (folder / "plan").write_bytes(json_bytes(dict(image="raw", sheet="sheet", sub="sub", lbn_origin=parts[3])))
        task = "inspect"
    elif task == "build":
        pages(folder, parts[1] == "fan", parts[2] == "edit", int(parts[3]))
    elif task == "migrate":
        save(folder, int(parts[1]))
    elif task in ("diff", "ne"):
        from test_ne_tools import declaration, fixture

        left = (fixture() if task == "ne" else b"").ljust(8 << 20, b"\0")
        right = bytearray(left)
        for i in range(int(parts[1])):
            offset = 4096 + i * (4096 if parts[2] == "spread" else 128)
            right[offset : offset + 8] = b"x" * 8
        (folder / "left").write_bytes(left)
        (folder / "right").write_bytes(right)
        if task == "diff":
            return [COMPARE, "left", "right", "--json"], int(left != right)
        manifest = declaration(left, bytes(right))
        manifest["byte_changes"] = []
        (folder / "manifest").write_bytes(json_bytes(manifest))
        return [
            NE,
            "audit-patch",
            "--input",
            "left",
            "--patched",
            "right",
            "--manifest",
            "manifest",
            "--output",
            "out",
        ], int(left != right)
    else:
        fmt, _ = image_files(folder, task, int(parts[1]), parts[2])
        action = ["--export", "out"] if parts[3] == "export" else ["--replace", parts[3], "--out", "out"]
        return [ALICE, "source", "--format", fmt, *action], 0
    return [PRODUCTION, task, "--plan", "plan", "--out", "out"], 0
