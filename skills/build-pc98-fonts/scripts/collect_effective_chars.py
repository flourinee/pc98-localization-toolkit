#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Collect final effective text and explicit supplementary UI/name/credit sources."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "assets"))
sys.path.insert(0, str(ROOT.parent / "pc98-runtime"))
from common.collector import CharacterCollector
from common.pc98_font import FontToolError
from pc98_toolkit.text_manifest import atomic_json, digest, effective_records, load, read_json

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.io import CLI_ERRORS


def collect(manifest, overrides=(), extras=(), encoding="shift_jis", selection="cjk"):
    rows = effective_records(load(manifest), overrides)
    collector = CharacterCollector(encoding, selection)
    originals = []
    translated = []
    for row in rows:
        if row["scope"] in ("structural", "resource_key", "empty"):
            continue
        if row["effective_source"] == "original_text":
            originals.append(
                {
                    "id": row["id"],
                    "file": row["file"],
                    "raw_hex": row["raw_hex"],
                    "codec": row.get("codec", ""),
                    "scope": row["scope"],
                }
            )
        else:
            collector.add(row["effective_text"], row["id"] + ":" + row["effective_source"])
            translated.append(row["id"])
    extra_ids = set()
    for path in extras:
        data = read_json(path)
        if data.get("format") != "pc98-font-extra-text-v1" or not isinstance(data.get("texts"), list):
            raise ValueError("extras require pc98-font-extra-text-v1")
        for item in data["texts"]:
            if (
                not item.get("id")
                or item["id"] in extra_ids
                or item.get("kind") not in ("ui", "name", "credits", "branch")
            ):
                raise ValueError("duplicate/missing extra ID or unknown kind")
            extra_ids.add(item["id"])
            if not isinstance(item.get("text"), str) or digest(item["text"].encode("utf-8")) != item.get("text_sha256"):
                raise ValueError("extra text fingerprint mismatch")
            collector.add(item["text"], str(path) + ":" + item["id"])
    paths = [manifest, *overrides, *extras]
    result = dict(collector.data([str(p) for p in paths]))
    result.update(
        input_hashes=[{"path": str(Path(p).resolve()), "sha256": digest(Path(p).read_bytes())} for p in paths],
        effective_translation_ids=translated,
        active_originals=originals,
        extra_ids=sorted(extra_ids),
    )
    return result


def main():
    p = ConfiguredParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--overrides", type=Path, action="append", default=[])
    p.add_argument("--extras", type=Path, action="append", default=[])
    p.add_argument("--encoding", default="shift_jis")
    p.add_argument("--selection", choices=["cjk", "unencodable", "all"], default="cjk")
    p.add_argument("--out", type=Path, required=True)
    a = configured_args(p, "build-pc98-fonts", "collect_effective_chars.py")
    try:
        if a.out.resolve() in {p.resolve() for p in [a.manifest, *a.overrides, *a.extras]}:
            raise ValueError("output must differ from inputs")
        report = collect(a.manifest, a.overrides, a.extras, a.encoding, a.selection)
        atomic_json(a.out, report)
        print(f"collected {len(report['characters'])} characters")
        return 0
    except (FontToolError, *CLI_ERRORS) as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
