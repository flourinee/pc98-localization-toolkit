#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify bundled WQY/common assets and create a deterministic GPL source release."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit import options as runtime_options  # noqa: F401 - legacy import
from pc98_toolkit.font_package import ReleaseError, copy_file
from pc98_toolkit.font_package import copy_options_runtime as _copy_runtime
from pc98_toolkit.io import CLI_ERRORS, publish_file

TTF_HASH = "F6CEE919184896FBCB2DD9CA3F9EC51E697665C56215D13941D5837C4C12C42D"
PCF_HASH = "B06542A4A5E75E64FF7D1E2A4335F47F75761BBA4D3EDFAA9369DFE2E4FDEF4B"
FORBIDDEN_SUFFIXES = {
    ".bmp",
    ".sel",
    ".exe",
    ".com",
    ".mes",
    ".hdi",
    ".fdi",
    ".d88",
    ".img",
    ".iso",
}
REQUIRED = (
    "__init__.py",
    "pc98_font.py",
    "fontmap_tool.py",
    "FONT_SOURCE_AND_LICENSES/GPL-2.0.txt",
    "FONT_SOURCE_AND_LICENSES/Font-exception-2.0.txt",
    "FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt",
    "FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md",
    "FONT_SOURCE_AND_LICENSES/WenQuanYi Bitmap Song 15px.ttf",
    "FONT_SOURCE_AND_LICENSES/wenquanyi_11pt.pcf",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def verify_assets(skill_root: Path) -> dict[str, object]:
    common = skill_root / "assets" / "common"
    missing = [name for name in REQUIRED if not (common / name).is_file()]
    if missing:
        raise ReleaseError("missing required release assets: " + ", ".join(missing))
    if not (skill_root / "assets" / "GENERIC_NOTICE.txt").is_file():
        raise ReleaseError("missing generic source/modification notice")
    forbidden = [
        str(path.relative_to(common)).replace("\\", "/")
        for path in common.rglob("*")
        if path.is_file() and path.suffix.lower() in FORBIDDEN_SUFFIXES
    ]
    if forbidden:
        raise ReleaseError("forbidden game-like assets in common bundle: " + ", ".join(forbidden))
    ttf = common / "FONT_SOURCE_AND_LICENSES" / "WenQuanYi Bitmap Song 15px.ttf"
    pcf = common / "FONT_SOURCE_AND_LICENSES" / "wenquanyi_11pt.pcf"
    actual_ttf = sha256(ttf)
    actual_pcf = sha256(pcf)
    if actual_ttf != TTF_HASH or actual_pcf != PCF_HASH:
        raise ReleaseError(
            f"source font hash mismatch: TTF={actual_ttf} (expected {TTF_HASH}), PCF={actual_pcf} (expected {PCF_HASH})"
        )
    return {
        "skill_root": str(skill_root),
        "required_files": len(REQUIRED),
        "ttf_sha256": actual_ttf,
        "pcf_sha256": actual_pcf,
        "forbidden_assets": forbidden,
        "ok": True,
    }


def copy_options_runtime(target: Path, skill_root: Path) -> None:
    """Retain the historical import and copy callback."""
    _copy_runtime(target, skill_root, copy=copy_file)


def stage_release(skill_root: Path, root: Path, interchange_dir: Path | None) -> None:
    common = skill_root / "assets" / "common"
    licenses = common / "FONT_SOURCE_AND_LICENSES"
    copy_file(licenses / "GPL-2.0.txt", root / "LICENSES" / "GPL-2.0.txt")
    copy_file(licenses / "Font-exception-2.0.txt", root / "LICENSES" / "Font-exception-2.0.txt")
    copy_file(skill_root / "assets" / "GENERIC_NOTICE.txt", root / "NOTICE.txt")
    copy_file(licenses / "WQY_AUTHORS.txt", root / "AUTHORS.txt")
    copy_file(licenses / "AMUSEMENTCLUB_README.md", root / "UPSTREAM_CONVERSION.md")
    copy_file(licenses / "WenQuanYi Bitmap Song 15px.ttf", root / "source" / "fonts" / "WenQuanYi Bitmap Song 15px.ttf")
    copy_file(licenses / "wenquanyi_11pt.pcf", root / "source" / "fonts" / "wenquanyi_11pt.pcf")
    for module in common.glob("*.py"):
        copy_file(module, root / "source" / "common" / module.name)
    copy_file(Path(__file__).resolve(), root / "source" / "package_gpl_release.py")
    for name in ("build_wqy_interchange.py", "build_font_interchange.py"):
        copy_file(skill_root / "scripts" / name, root / "source" / name)
    copy_options_runtime(root / "source", skill_root)
    adapter_source = skill_root / "scripts" / "font_container_adapter.py"
    copy_file(adapter_source, root / "source" / "font_container_adapter.py")
    if interchange_dir is not None:
        expected = {
            "pc98-wqy-glyph-interchange.bin",
            "pc98-wqy-glyph-interchange.json",
            "pc98-wqy-glyph-atlas.png",
        }
        actual = {path.name for path in interchange_dir.iterdir() if path.is_file()}
        missing = expected - actual
        extra = actual - expected
        if missing or extra:
            raise ReleaseError(
                "interchange directory must contain exactly the three generated files; "
                f"missing={sorted(missing)}, extra={sorted(extra)}"
            )
        manifest_path = interchange_dir / "pc98-wqy-glyph-interchange.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        if manifest.get("format") != "pc98-wqy-glyph-interchange-v1":
            raise ReleaseError("unsupported glyph interchange manifest")
        if str(manifest.get("source_font_sha256")).upper() != TTF_HASH:
            raise ReleaseError("glyph component source font hash does not match bundled WQY TTF")
        binary = interchange_dir / "pc98-wqy-glyph-interchange.bin"
        if str(manifest.get("interchange_sha256")).upper() != sha256(binary):
            raise ReleaseError("glyph interchange binary hash disagrees with its manifest")
        for name in sorted(expected):
            copy_file(interchange_dir / name, root / "dist" / name)
    building = "\n".join(
        [
            "# Building and using the GPL source package",
            "",
            "License expression: GPL-2.0-only WITH Font-exception-2.0 for the font and derived glyphs; "
            "GPL-2.0-only for the bundled project Python tools.",
            "",
            "The package intentionally contains no original game bitmap, executable, script, disk image, "
            "or translated data. Supply any game template locally and do not redistribute a mixed output "
            "unless you have rights to the whole file.",
            "",
            "Example map workflow from this release root:",
            "",
            "```powershell",
            "python source/common/fontmap_tool.py collect --csv <translation.csv> --out required_chars.json",
            "python source/common/fontmap_tool.py build-map --chars required_chars.json "
            "--profile <GAME_FONT_LAYOUT.json> --out font_map.json",
            "python source/common/fontmap_tool.py render --template <USER_OWNED_TEMPLATE.BMP> --map font_map.json "
            '--font "source/fonts/WenQuanYi Bitmap Song 15px.ttf" --font-size 18 --scale 1 '
            "--render-mode native-mask --out <LOCAL_OUTPUT.BMP>",
            "```",
            "",
            "Use `--help` on each subcommand for the exact options in this source revision. Preserve NOTICE, "
            "AUTHORS, both license files, corresponding source, and modification notices when redistributing.",
            "",
            "",
            "Build an optional neutral WQY interchange. This is not a game's native font container:",
            "",
            "```powershell",
            "python source/build_wqy_interchange.py --map <font_map.json> "
            '--font "source/fonts/WenQuanYi Bitmap Song 15px.ttf" --common-root source --out-dir interchange',
            "```",
            "",
        ]
    )
    (root / "BUILDING.md").write_text(building, encoding="utf-8", newline="\n")


def write_sums(root: Path) -> None:
    entries = []
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if path.is_file() and path.name != "SHA256SUMS":
            relative = path.relative_to(root).as_posix()
            entries.append(f"{sha256(path)}  {relative}")
    (root / "SHA256SUMS").write_text("\n".join(entries) + "\n", encoding="utf-8", newline="\n")


def deterministic_zip(root: Path, output: Path, *, force: bool = False) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".font-release-", dir=output.parent) as temp:
        staged = Path(temp) / output.name
        _write_zip(root, staged)
        publish_file(staged, output, overwrite=force)


def _write_zip(root: Path, output: Path) -> None:
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
            if not path.is_file():
                continue
            relative = Path(root.name) / path.relative_to(root)
            info = zipfile.ZipInfo(relative.as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_STORED)


def main() -> int:
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "package"))
    parser.add_argument("--skill-root", type=Path, default=Path(__file__).resolve().parents[2] / "build-pc98-fonts")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--interchange-dir", type=Path)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--map", type=Path)
    parser.add_argument("--release-root", type=Path)
    args = configured_args(parser, "build-pc98-release", "package_gpl_release.py")
    if args.pc98_options and not args.release_root:
        source_mode = args.pc98_options["font_sources"]
        if source_mode == "none" or (source_mode == "profile") != bool(args.profile):
            parser.error("font_sources must match this source-package operation (wqy or profile)")
    try:
        if args.release_root:
            root = args.release_root.resolve()
            if args.command != "package" or args.out is None:
                raise ReleaseError("--release-root requires package --out")
            if args.out.resolve().is_relative_to(root):
                raise ReleaseError("repacked ZIP must be outside release root")
            lines = (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
            expected = {}
            for line in lines:
                value, name = line.split("  ", 1)
                target = (root / name).resolve()
                if not target.is_relative_to(root) or name in expected:
                    raise ReleaseError("unsafe/duplicate checksum entry")
                expected[name] = value
                if sha256(target) != value:
                    raise ReleaseError("release checksum mismatch: " + name)
            actual = {
                p.relative_to(root).as_posix()
                for p in root.rglob("*")
                if p.is_file() and p.name != "SHA256SUMS" and "__pycache__" not in p.parts and p.suffix != ".pyc"
            }
            if actual != set(expected):
                raise ReleaseError("release contents differ from SHA256SUMS")
            # Rebuild a clean staging tree so local Python caches cannot enter the ZIP.
            with tempfile.TemporaryDirectory(prefix="pc98-font-repack-") as temp:
                staged = Path(temp) / root.name
                for name in sorted(expected):
                    copy_file(root / name, staged / name)
                copy_file(root / "SHA256SUMS", staged / "SHA256SUMS")
                deterministic_zip(staged, args.out.resolve(), force=args.force)
            print(json.dumps({"ok": True, "output_sha256": sha256(args.out)}, indent=2))
            return 0
        profile: dict[str, object] | None = None
        if args.profile:
            from pc98_toolkit.font_sources import load_profile, profile_inputs

            profile = load_profile(args.profile, distribution=True)
            sources = profile["sources"]
            assert isinstance(sources, list)
            report: dict[str, object] = {"ok": True, "sources": len(sources)}
        else:
            report = verify_assets(args.skill_root.resolve())
        if args.command == "package":
            if args.out is None:
                parser.error("package requires --out")
            output = args.out.resolve()
            roots = [args.skill_root.resolve(), Path(__file__).resolve().parent]
            if args.interchange_dir:
                roots.append(args.interchange_dir.resolve())
            inputs = {p.resolve() for p in (args.profile, args.map) if p}
            if args.profile and profile is not None:
                from pc98_toolkit.font_sources import profile_inputs

                inputs.update(profile_inputs(profile, args.profile.parent))
            if output in inputs or any(output.is_relative_to(folder) for folder in roots):
                raise ReleaseError("ZIP output must be separate from release inputs")
            with tempfile.TemporaryDirectory(prefix="pc98-wqy-gpl-") as temporary:
                root = Path(temporary) / ("pc98-font-sources" if args.profile else "pc98-wqy-common-gpl")
                root.mkdir()
                interchange_dir = args.interchange_dir.resolve() if args.interchange_dir else None
                if interchange_dir is not None and not interchange_dir.is_dir():
                    raise ReleaseError(f"interchange directory does not exist: {interchange_dir}")
                if args.profile and profile is not None:
                    from package_font_sources import stage

                    report.update(
                        stage(args.profile, args.skill_root.resolve(), root, args.map, interchange_dir, profile=profile)
                    )
                else:
                    stage_release(args.skill_root.resolve(), root, interchange_dir)
                write_sums(root)
                deterministic_zip(root, output, force=args.force)
            report["output"] = str(output)
            report["output_sha256"] = sha256(output)
            report["output_bytes"] = output.stat().st_size
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (ReleaseError, *CLI_ERRORS) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
