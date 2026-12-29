# SPDX-License-Identifier: GPL-2.0-only
"""Portable runtime required by the WQY and multi-source font packagers."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import shutil

from . import options as runtime_options


class ReleaseError(RuntimeError):
    pass


def copy_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def copy_options_runtime(target: Path, skill_root: Path, *, copy: Callable[[Path, Path], None] = copy_file) -> None:
    """Include the options facade and its complete namespace dependency closure."""
    package = Path(runtime_options.__file__).resolve().parent
    copy(package.parent / "pc98_options.py", target / "pc98_options.py")
    for name in (
        "__init__.py",
        "options.py",
        "cli_options.py",
        "io.py",
        "errors.py",
        "project_options.json",
        "font_codec.py",
        "font_sources.py",
        "font_package.py",
        "graphics.py",
        "native.py",
    ):
        copy(package / name, target / "pc98_toolkit" / name)
    for filename in ("options.json", "defaults.json"):
        copy(skill_root / "config" / filename, target / "build-pc98-fonts/config" / filename)
    dependencies = package.parents[2] / "requirements.in"
    if not dependencies.is_file():
        dependencies = package / "font-requirements.in"
    pins = [
        line
        for line in dependencies.read_text("ascii").splitlines()
        if line.lower().startswith(("pillow==", "fonttools=="))
    ]
    if len(pins) != 2:
        raise ReleaseError("missing font dependency pins")
    (target / "requirements.lock").write_text("\n".join(pins) + "\n", encoding="ascii", newline="\n")
