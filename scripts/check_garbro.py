#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise a real local GARbro installation using only generated images and an ALD."""

import argparse
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def run(skills: Path, directory: Path | None, root: Path) -> None:
    sys.path.insert(0, str(skills / "pc98-runtime"))
    from pc98_toolkit.formats.archives import read_ald
    from pc98_toolkit.formats.qnt import encode_qnt
    from pc98_toolkit.formats.raster import Raster
    from pc98_toolkit.io import json_bytes, read_json, sha256_file

    tool = skills / "rebuild-pc98-images/scripts/garbro.py"
    config = root / "options.json"
    config.write_bytes(
        json_bytes(
            {
                "format": "pc98-skill-options-v1",
                "skill": "rebuild-pc98-images",
                "options": {"garbro_directory": str(directory)} if directory else {},
            }
        )
    )

    def invoke(command: str, source: Path, name: str, *flags: str, reject: bool = False) -> dict[str, Any]:
        output = root / name
        reply = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                tool,
                command,
                source,
                "--config",
                config,
                "--out-dir",
                output,
                *flags,
            ],
            capture_output=True,
            encoding="utf8",
            cwd=root,
        )
        if reject:
            if reply.returncode != 2 or output.exists():
                raise RuntimeError(f"Unexpected publication for {name}: {reply.stdout} {reply.stderr}")
            return {}
        if reply.returncode:
            raise RuntimeError(reply.stderr)
        result = read_json(output / "manifest.json")
        if result["source_sha256"] != sha256_file(source):
            raise RuntimeError("Input fingerprint differs")
        return dict(result)

    # Three entries, including two with the same name. Archive paths must stay metadata.
    table = b"".join(n.to_bytes(3, "little") for n in range(1, 6))
    aliases = b"".join(bytes([1, k, 0]) for k in (1, 2, 3, 1))
    raw = table.ljust(256, b"\0") + aliases.ljust(256, b"\0")
    for name, body in [(b"../outside", b"literal"), (b"same.qnt", b"placeholder"), (b"same.qnt", b"different")]:
        entry = struct.pack("<IIQ", 32, len(body), 0) + name.ljust(16, b"\0") + body
        raw += entry.ljust(256, b"\0")
    raw += struct.pack("<IIBH5x", 0x014C4E, 16, 1, 3)
    image = Raster(16, 12, 24, bytes(i % 251 for i in range(16 * 12 * 3)), alpha=bytes(range(16 * 12)))
    encoded = encode_qnt(image)
    archive = root / "sample.ald"
    archive.write_bytes(read_ald(raw).rebuild_checked([(1, encoded)], read_ald))
    original = sha256_file(archive)
    catalog = invoke("list", archive, "catalog")
    if [r["name"] for r in catalog["entries"]] != ["../outside", "same.qnt", "same.qnt"]:
        raise RuntimeError("Names or order differ")
    checked = invoke("verify-ald", archive, "checked")
    if checked["verification"]["checked"] != 3 or checked["entries"][0]["logical_ids"] != [1, 4]:
        raise RuntimeError("ALD aliases or entry count differ")
    invoke("extract", archive, "files", "--all")
    for i, expected in enumerate([b"literal", encoded, b"different"]):
        if (root / "files" / f"{i:06d}.bin").read_bytes() != expected:
            raise RuntimeError(f"Entry {i} differs")
    invoke("extract", archive, "pictures", "--index", "1", "--png")
    invoke("image", root / "files/000001.bin", "single")
    expected_image = Image.frombytes("RGB", (16, 12), image.pixels)
    expected_image.putalpha(Image.frombytes("L", (16, 12), image.alpha))
    for path in (root / "single/image.png", root / "pictures/000001.png"):
        with Image.open(path) as preview:
            if preview.size != (16, 12) or preview.convert("RGBA").tobytes() != expected_image.tobytes():
                raise RuntimeError("Decoded image differs")
    invoke("extract", archive, "limited", "--all", "--max-bytes", "8", reject=True)
    invoke("extract", archive, "invalid", "--index", "3", reject=True)
    if (root / "outside").exists() or sha256_file(archive) != original or list(root.glob(".pc98-garbro-*")):
        raise RuntimeError("Unexpected file changes")
    print(json.dumps(checked["verification"], ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--garbro-dir", type=Path, help="Omit to exercise installer-managed libraries")
    parser.add_argument("--skills-dir", default=ROOT / "skills", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="pc98-garbro-check-") as path:
        run(args.skills_dir.resolve(), args.garbro_dir.resolve() if args.garbro_dir else None, Path(path))
