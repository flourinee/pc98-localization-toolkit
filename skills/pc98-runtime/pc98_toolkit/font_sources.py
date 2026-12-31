#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Hash-bound source profiles shared by multi-font builds and source packaging."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .io import sha256_file

sha = sha256_file


def file_item(root: Path, item: dict[str, Any]) -> Path:
    path = (root / str(item["path"])).resolve()
    if sha(path) != item["sha256"].lower():
        raise ValueError(f"source hash mismatch: {path}")
    return path


def profile_inputs(profile: dict[str, Any], directory: Path) -> Iterator[Path]:
    """Files identified by the source profile, including distribution evidence."""
    for source in profile["sources"]:
        for item in (source, *source.get("license_files", []), *source.get("source_files", [])):
            yield (directory / item["path"]).resolve()


def load_profile(path: Path, *, distribution: bool = False) -> dict[str, Any]:
    path = Path(path)
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("format") != "pc98-font-sources-v1" or not data.get("sources"):
        raise ValueError("expected nonempty pc98-font-sources-v1")
    ids = set()
    for source in data["sources"]:
        if (
            not isinstance(source.get("id"), str)
            or not source["id"]
            or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in source["id"])
            or source["id"] in ids
        ):
            raise ValueError("duplicate/unsafe source id")
        ids.add(source["id"])
        file_item(path.parent, source)
        if not isinstance(source.get("font_size"), int) or source["font_size"] < 1 or not source.get("license"):
            raise ValueError("source requires native font_size and license")
        if source.get("render_mode", "native-mask") not in ("native-mask", "native", "fit"):
            raise ValueError("unknown render mode")
        for field in ("license_files", "source_files"):
            for item in source.get(field, []):
                file_item(path.parent, item)
        if distribution and (
            not source.get("license_files")
            or not source.get("notice")
            or source["license"].lower() in ("unknown", "unverified")
        ):
            raise ValueError("distribution requires established license files and modification/provenance notice")
    if data.get("default_source") not in ids:
        raise ValueError("unknown default source")
    for char, identifier in data.get("glyph_sources", {}).items():
        if len(char) != 1 or identifier not in ids:
            raise ValueError("invalid glyph source override")
    return data


def wqy_profile(skill_root: Path) -> dict[str, Any]:
    root = Path(skill_root) / "assets" / "common" / "FONT_SOURCE_AND_LICENSES"

    def item(name: str) -> dict[str, str]:
        path = root / name
        return {"path": str(path.resolve()), "sha256": sha(path)}

    return {
        "format": "pc98-font-sources-v1",
        "default_source": "wqy",
        "glyph_sources": {},
        "sources": [
            {
                "id": "wqy",
                **item("WenQuanYi Bitmap Song 15px.ttf"),
                "font_size": 18,
                "font_index": 0,
                "render_mode": "native-mask",
                "license": "GPL-2.0-only WITH Font-exception-2.0",
                "license_files": [item("GPL-2.0.txt"), item("Font-exception-2.0.txt")],
                "source_files": [item("wenquanyi_11pt.pcf"), item("WQY_AUTHORS.txt"), item("AMUSEMENTCLUB_README.md")],
                "notice": (
                    "WenQuanYi upstream sources retained; derived glyph construction and source selections "
                    "are recorded in the build manifest."
                ),
            }
        ],
    }
