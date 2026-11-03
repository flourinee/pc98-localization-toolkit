# SPDX-License-Identifier: GPL-2.0-only
"""Public result and adapter types; serialized v1/v2 field names stay unchanged."""
from __future__ import annotations

from typing import Any, Literal, Protocol, Required, TypedDict

from .engine_adapter import EngineAdapter

StageStatus = Literal['pending', 'in_progress', 'complete', 'blocked', 'stale']


class TextManifest(TypedDict):
    format: str
    adapter_id: str
    files: list[dict[str, Any]]


class ProjectManifest(TypedDict):
    format: str
    project: dict[str, Any]
    artifacts: dict[str, dict[str, Any]]
    stages: dict[str, dict[str, Any]]


class AuditChecks(TypedDict):
    encoded_text: bool
    controls: bool
    no_edit_roundtrip: bool


class AuditReport(TypedDict, total=False):
    format: Required[str]
    ok: Required[bool]
    checks: Required[AuditChecks]
    files: list[dict[str, Any]]
    inputs: list[dict[str, Any]]


class ProjectReport(TypedDict, total=False):
    ok: Required[bool]
    ready: Required[bool]
    problems: list[str]
    stale_stages: dict[str, str]


class AdapterFactory(Protocol):
    def __call__(self, profile: dict[str, Any], file_entry: dict[str, Any]) -> EngineAdapter:
        """Construct the adapter for exactly one source file and confirmed profile."""
        ...
