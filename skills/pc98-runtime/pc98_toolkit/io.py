# SPDX-License-Identifier: GPL-2.0-only
"""Deterministic JSON, streaming hashes and exclusive temporary-file replacement."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from .errors import ToolkitError

PathLike = str | os.PathLike[str]


def digest(data: bytes | bytearray) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: PathLike) -> str:
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _unique_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        if key in result:
            raise ToolkitError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def read_json(path: PathLike) -> Any:
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=_unique_pairs)


def fingerprint(value: Any) -> str:
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return digest(content.encode('utf-8'))


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')


def atomic_write(path: PathLike, payload: bytes, *, expected: str | None = None, backup: bool = False) -> None:
    """Replace on the same filesystem; never remove another writer's staging file.

    expected checks the previous bytes before staging and immediately before
    replacement. All cooperating writers use the exclusive .tmp staging file.
    backup is an explicit project-data policy; toolkit source history uses Git.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if expected is not None and (not target.exists() or sha256_file(target) != expected):
        raise ToolkitError('manifest changed before write')
    temporary = target.with_name(target.name + '.tmp')
    owned = False
    try:
        with temporary.open('xb') as stream:
            owned = True
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if expected is not None:
            prior = target.read_bytes()
            if digest(prior) != expected:
                raise ToolkitError('manifest changed before replacement')
            if backup:
                target.with_name(target.name + '.bak').write_bytes(prior)
        os.replace(temporary, target)
    finally:
        if owned:
            temporary.unlink(missing_ok=True)


def atomic_json(path: PathLike, value: Any, *, expected: str | None = None, backup: bool = False) -> None:
    atomic_write(path, json_bytes(value), expected=expected, backup=backup)
