# SPDX-License-Identifier: GPL-2.0-only
"""Optional, deployment-local compute functions. Never retry an operation after an error."""
from __future__ import annotations

import functools
import importlib
import importlib.machinery
import os
from pathlib import Path
import sysconfig
from types import ModuleType
from typing import Any, Callable, cast

from .io import read_json, sha256_file

API = 1
MANIFEST = 'native-manifest.json'
MODULE = '_pc98_native'
PACKAGE = Path(__file__).resolve().parent
FILENAME = MODULE + importlib.machinery.EXTENSION_SUFFIXES[0]
# LZSS decode remains opt-in. A single 128 KiB job missed the startup-inclusive gate.
ENABLED = frozenset({'lzss_compress', 'decode_planar', 'compare_indexed', 'pcm_stats', 'verify_bitmap'})
_used: set[str] = set()


def capabilities(module: ModuleType) -> list[str]:
    return sorted(k for k in dir(module) if not k.startswith('_') and callable(getattr(module, k)))


def compatible(info: dict[str, Any]) -> bool:
    return (info.get('format') == 'pc98-native-v1' and info.get('api') == API
            and info.get('filename') == FILENAME and info.get('platform') == sysconfig.get_platform())


@functools.cache
def _extension() -> ModuleType | None:
    manifest = PACKAGE / MANIFEST
    if not manifest.is_file():
        return None
    info = read_json(manifest)
    if not isinstance(info, dict) or info.get('format') != 'pc98-native-v1':
        raise ValueError("invalid native manifest")
    if not compatible(info):
        return None
    binary = PACKAGE / FILENAME
    if binary.is_symlink() or sha256_file(binary) != info.get('sha256'):
        raise ValueError("native extension hash mismatch")
    module = importlib.import_module('.' + MODULE, __package__)
    if (not module.__file__ or Path(module.__file__).resolve() != binary or module.API_VERSION != API
            or capabilities(module) != info.get('capabilities')):
        raise ValueError("native extension differs from manifest")
    return module


def resolve(name: str, skills: Path) -> Callable[..., Any] | None:
    mode = os.environ.get('PC98_BACKEND', 'auto')
    if mode not in ('python', 'auto', 'native'):
        raise ValueError('PC98_BACKEND must be python, native or auto')
    if mode == 'python' or (mode == 'auto' and name not in ENABLED):
        return None
    if skills != PACKAGE.parents[1]:
        raise ValueError("a different pc98-runtime deployment is loaded")
    module = _extension()
    fn = getattr(module, name, None)
    if not callable(fn):
        if mode == 'native':
            raise ValueError(f"required native capability unavailable: {name}")
        return None
    _used.add(name)
    return cast(Callable[..., Any], fn)


def selftest() -> None:
    """Test the installed extension directly before publishing a staged runtime."""
    module = _extension()
    if module is None:
        raise ValueError("missing or incompatible native extension")
    p = (4096, 18, 3, 4078, 1, 2, 0, False, False)
    packed = bytes.fromhex("01 41 00 0f")
    if module.lzss_compress(b"A" * 19, p) != packed or module.lzss_decompress(packed, 19, p) != b"A" * 19:
        raise ValueError("native LZSS self-test failed")
    if module.decode_planar(bytes(131072)) != bytes(256000):
        raise ValueError("native VRAM self-test failed")
    if module.compare_indexed(b'\0', b'\1', 1, 1, [1], [0, 1]) != [(1, [0, 0, 0, 0]), (0, None)]:
        raise ValueError("native palette self-test failed")
    if module.pcm_stats(b'\0\0\0\x80' * 4, 4) != (4, 4, 4, 1 << 31, 1, 0):
        raise ValueError("native PCM self-test failed")
    sample = (bytes(4), 4, True, True)
    if module.verify_bitmap(sample, None, 8, 1, 1, 1, [(0, 0)]) != ([0], 0, 0):
        raise ValueError("native bitmap self-test failed")


def used_capabilities() -> frozenset[str]:
    return frozenset(_used)
