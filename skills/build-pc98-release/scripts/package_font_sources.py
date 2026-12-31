#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Stage a source-attributed multi-font release; used by package_gpl_release.py."""

import copy
import json
import subprocess
import sys
from pathlib import Path


def stage(profile_path, skill_root, root, map_path=None, interchange_dir=None, *, profile=None):
    font_scripts = Path(skill_root) / "scripts"
    from pc98_toolkit.font_package import copy_file, copy_options_runtime
    from pc98_toolkit.font_sources import file_item, load_profile, sha

    profile_path = Path(profile_path)
    if profile is None:
        profile = load_profile(profile_path, distribution=True)
    root = Path(root)
    common = Path(skill_root) / "assets" / "common"

    for module in common.glob("*.py"):
        copy_file(module, root / "source" / "assets" / "common" / module.name)
    for name in (
        "font_sources.py",
        "build_font_interchange.py",
        "build_wqy_interchange.py",
        "font_container_adapter.py",
    ):
        copy_file(font_scripts / name, root / "source" / "scripts" / name)
    copy_options_runtime(root / "source", Path(skill_root))
    copy_file(common / "FONT_SOURCE_AND_LICENSES" / "GPL-2.0.txt", root / "LICENSES" / "tools-GPL-2.0.txt")
    portable = copy.deepcopy(profile)
    allowed = {
        ".ttf",
        ".otf",
        ".ttc",
        ".pcf",
        ".bdf",
        ".sfd",
        ".txt",
        ".md",
        ".c",
        ".h",
        ".py",
        ".json",
        ".yaml",
        ".yml",
        ".license",
        "",
    }
    for original, source in zip(profile["sources"], portable["sources"], strict=True):
        path = file_item(profile_path.parent, original)
        if path.suffix.lower() not in (".ttf", ".otf", ".ttc"):
            raise ValueError("renderable sources must be TTF/OTF/TTC")
        target = Path("fonts") / source["id"] / path.name
        copy_file(path, root / "source" / target)
        source["path"] = target.as_posix()
        for field, directory in (("license_files", "licenses"), ("source_files", "provenance")):
            for index, (item, out_item) in enumerate(zip(original.get(field, []), source.get(field, []), strict=True)):
                source_path = file_item(profile_path.parent, item)
                if source_path.suffix.lower() not in allowed:
                    raise ValueError("unsupported source/provenance file; do not include game containers")
                relative = Path(directory) / source["id"] / (str(index) + "-" + source_path.name)
                copy_file(source_path, root / "source" / relative)
                out_item["path"] = relative.as_posix()
    portable_path = root / "source" / "font-sources.json"
    portable_path.write_text(json.dumps(portable, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (root / "NOTICE.txt").write_text(
        "Tools: GPL-2.0-only. Each font retains its own license; "
        "the WQY font exception does not apply to other fonts.\n\n"
        + "\n".join(s["id"] + ": " + s["license"] + "\n" + s["notice"] for s in profile["sources"])
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if map_path:
        copy_file(Path(map_path), root / "source" / "font-map.json")
    columns = 32
    if interchange_dir:
        if map_path is None:
            raise ValueError("multi-source component packaging requires --map")
        original_dir = Path(interchange_dir)
        if {p.name for p in original_dir.iterdir() if p.is_file()} != {"glyphs.bin", "glyphs.json", "atlas.png"}:
            raise ValueError("component directory must contain exactly glyphs.bin, glyphs.json and atlas.png")
        component = json.loads((original_dir / "glyphs.json").read_text(encoding="utf-8"))
        if (
            component.get("format") != "pc98-glyph-interchange-v2"
            or component.get("profile_sha256") != sha(profile_path)
            or component.get("map_sha256") != sha(map_path)
            or component.get("interchange_sha256") != sha(original_dir / "glyphs.bin")
        ):
            raise ValueError("component/profile/map identity mismatch")
        defaults = component.get("build_options", {}).get("source_defaults", {})
        if set(defaults) - {"font_index", "threshold", "render_mode", "x_offset", "y_offset"}:
            raise ValueError("unknown font build defaults")
        columns = component.get("build_options", {}).get("columns", 32)
        portable["sources"] = [{**defaults, **source} for source in portable["sources"]]
        portable_path.write_text(
            json.dumps(portable, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        from PIL import Image

        dist = root / "dist"
        # Exercise the portable source closure in its own interpreter.
        run = subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                "-B",
                str(root / "source/scripts/build_font_interchange.py"),
                "build",
                "--profile",
                str(portable_path),
                "--map",
                str(root / "source/font-map.json"),
                "--out-dir",
                str(dist),
                "--columns",
                str(columns),
            ],
            capture_output=True,
            encoding="utf-8",
        )
        if run.returncode:
            raise ValueError(run.stderr)
        rebuilt = json.loads((dist / "glyphs.json").read_text(encoding="utf-8"))
        if (
            component["entries"] != rebuilt["entries"]
            or component["interchange_sha256"] != rebuilt["interchange_sha256"]
        ):
            raise ValueError("component glyphs differ from the portable source build")
        with Image.open(original_dir / "atlas.png") as supplied, Image.open(dist / "atlas.png") as expected:
            if (
                supplied.mode != expected.mode
                or supplied.size != expected.size
                or supplied.tobytes() != expected.tobytes()
            ):
                raise ValueError("component atlas differs from the portable source build")
    for name in ("package_gpl_release.py", "package_font_sources.py"):
        copy_file(Path(__file__).parent / name, root / "source" / name)
    (root / "BUILDING.md").write_text(
        "# Rebuild the font component\n\n"
        "Install source/requirements.lock in an isolated environment. Source hashes and individual license texts "
        "are recorded in source/font-sources.json.\n\n"
        "When a map is included:\n\n"
        "    python source/scripts/build_font_interchange.py build --profile source/font-sources.json "
        "--map source/font-map.json --out-dir rebuilt --columns "
        + str(columns)
        + "\n\nNative game adapters remain project inputs. This package contains source fonts and neutral "
        "source-derived glyphs, not a game font template. Repack verified unchanged release contents with:\n\n"
        "    python source/package_gpl_release.py package --release-root . --out ../repacked.zip\n",
        encoding="utf-8",
        newline="\n",
    )
    return {"profile_sha256": sha(profile_path), "sources": len(profile["sources"]), "ok": True}
