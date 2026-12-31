# SPDX-License-Identifier: GPL-2.0-only
"""Deterministic JSON, streaming hashes and atomic file replacement."""

from __future__ import annotations

import csv
import filecmp
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
from typing import Any

from .errors import ToolkitError, require

PathLike = str | os.PathLike[str]
CLI_ERRORS = (ToolkitError, ValueError, OSError)


def digest(data: bytes | bytearray) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: PathLike) -> str:
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path: PathLike) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def fingerprint(value: Any) -> str:
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return digest(content.encode("utf-8"))


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


@contextmanager
def _write_lock(target: Path) -> Iterator[None]:
    """Serialize a local user's toolkit writers. Closing the descriptor releases the OS lock."""
    user_scope = "pc98-toolkit-write-locks"
    if sys.platform != "win32":
        user_scope += f"-{os.getuid()}"
    locks = Path(tempfile.gettempdir()) / user_scope
    locks.mkdir(mode=0o700, exist_ok=True)
    entry = target.parent.resolve() / target.name
    key = digest(os.fsencode(os.path.normcase(entry)))
    with (locks / key).open("a+b") as lock:
        lock.seek(0)
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def atomic_write(
    path: PathLike,
    payload: bytes,
    *,
    expected: str | None = None,
    backup: bool = False,
    overwrite: bool = True,
    before_replace: Callable[[], None] | None = None,
) -> None:
    """Atomically replace target on the same filesystem."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    temporary = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
        publish_file(
            temporary, target, overwrite=overwrite, expected=expected, backup=backup, before_replace=before_replace
        )
    finally:
        temporary.unlink(missing_ok=True)


def atomic_text(path: PathLike, text: str, *, encoding: str = "utf-8") -> None:
    atomic_write(path, text.encode(encoding))


def atomic_csv(path: PathLike, fields: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> None:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    atomic_text(path, stream.getvalue(), encoding="utf-8-sig")


def protect_inputs(destination: Path, inputs: Iterable[PathLike]) -> None:
    target = destination.resolve()
    if any(Path(source).resolve().is_relative_to(target) for source in inputs):
        raise ToolkitError(f"output overlaps an input: {destination}")


def publish_file(
    staged: Path,
    target: Path,
    *,
    overwrite: bool = True,
    expected: str | None = None,
    backup: bool = False,
    before_replace: Callable[[], None] | None = None,
) -> None:
    """Commit one complete file under the destination's write contract."""
    with _write_lock(target):
        if not overwrite and target.exists():
            raise FileExistsError(target)
        prior = target.read_bytes() if (expected is not None or backup) and target.exists() else None
        if expected is not None and (prior is None or digest(prior) != expected):
            raise ToolkitError("manifest changed before write")
        if before_replace is not None:
            before_replace()
        if backup and prior is not None:
            atomic_write(target.with_name(target.name + ".bak"), prior)
        os.replace(staged, target)


def publish_directory(
    staged: Path, destination: Path, *, replace: bool = False, expected: Mapping[str, str] | None = None
) -> None:
    """Publish staged files together. Existing editable outputs may only be reused verbatim."""
    destination = destination.resolve()
    with _write_lock(destination):
        if not destination.exists():
            staged.rename(destination)
            return
        updates = []
        directories = []
        for source in sorted(staged.rglob("*")):
            target = destination / source.relative_to(staged)
            if target.resolve() != target:
                raise ToolkitError(f"linked output path: {target}")
            if source.is_dir():
                if not target.exists():
                    directories.append(target)
                elif not target.is_dir():
                    raise FileExistsError(target)
                continue
            if target.exists():
                if not target.is_file():
                    raise FileExistsError(target)
                if expected is not None and sha256_file(target) not in (
                    expected[source.relative_to(staged).as_posix()],
                    sha256_file(source),
                ):
                    raise ToolkitError(f"modified deployment file: {target}")
                if not replace:
                    if filecmp.cmp(source, target, shallow=False):
                        continue
                    raise FileExistsError(f"edited output exists: {target}")
            updates.append((source, target))
        if not updates and not directories:
            return
        # Only the listed files belong to this publication. Preserve unrelated files.
        recovery = Path(tempfile.mkdtemp(prefix=".pc98-publish-", dir=destination))
        previous: list[tuple[Path, Path]] = []
        installed: list[Path] = []
        created = []
        try:
            for directory in directories:
                directory.mkdir()
                created.append(directory)
            for source, target in updates:
                if target.exists():
                    saved = recovery / str(len(previous))
                    target.replace(saved)
                    previous.append((saved, target))
                source.replace(target)
                installed.append(target)
        except BaseException:
            for target in reversed(installed):
                target.unlink()
            for saved, target in reversed(previous):
                saved.replace(target)
            for directory in reversed(created):
                directory.rmdir()
            recovery.rmdir()
            raise
        shutil.rmtree(recovery)


def atomic_json(
    path: PathLike,
    value: Any,
    *,
    expected: str | None = None,
    backup: bool = False,
    overwrite: bool = True,
    before_replace: Callable[[], None] | None = None,
) -> None:
    atomic_write(
        path, json_bytes(value), expected=expected, backup=backup, overwrite=overwrite, before_replace=before_replace
    )


def publish(output: Path, artifacts: Mapping[str, bytes], *, expected: Mapping[str, str] | None = None) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / "result"
        for name, payload in artifacts.items():
            path = stage / name
            require(path.resolve().is_relative_to(stage.resolve()) and not Path(name).is_absolute(), "unsafe artifact")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        publish_directory(stage, output, replace=expected is not None, expected=expected)


def source_path(root: Path, name: str) -> Path:
    windows = PureWindowsPath(name)
    require(
        bool(windows.parts)
        and windows.as_posix() == name
        and not windows.anchor
        and ":" not in name
        and ".." not in windows.parts
        and not any(re.fullmatch(r"(?i)(?:con|prn|aux|nul|com[1-9]|lpt[1-9])", p.split(".")[0]) for p in windows.parts)
        and all(part == part.rstrip(" .") for part in windows.parts),
        "invalid package path",
    )
    source = root.resolve() / name
    require(source.resolve() == source and source.is_file(), "missing or linked input")
    return source
