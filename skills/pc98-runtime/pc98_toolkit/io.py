# SPDX-License-Identifier: GPL-2.0-only
"""Deterministic JSON, streaming hashes and atomic file replacement."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from .errors import ToolkitError

PathLike = str | os.PathLike[str]
CLI_ERRORS = (ToolkitError, ValueError, OSError)


def digest(data: bytes | bytearray) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: PathLike) -> str:
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path: PathLike) -> Any:
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def fingerprint(value: Any) -> str:
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return digest(content.encode('utf-8'))


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')


def atomic_write(path: PathLike, payload: bytes, *, expected: str | None = None, backup: bool = False) -> None:
    """Atomically replace target on the same filesystem."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    prior = target.read_bytes() if (expected is not None or backup) and target.exists() else None
    if expected is not None and (prior is None or digest(prior) != expected):
        raise ToolkitError('manifest changed before write')
    fd, temp_name = tempfile.mkstemp(prefix=f'.{target.name}.', suffix='.tmp', dir=target.parent)
    temporary = Path(temp_name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload)
        if backup and prior is not None:
            target.with_name(target.name + '.bak').write_bytes(prior)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_json(path: PathLike, value: Any, *, expected: str | None = None, backup: bool = False) -> None:
    atomic_write(path, json_bytes(value), expected=expected, backup=backup)
