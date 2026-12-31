# SPDX-License-Identifier: GPL-2.0-only
"""Data contracts for parsed inputs and core operations.

Loaders/explicit validators establish these shapes. Core callers preserve them;
annotations do not perform runtime validation or change serialized identities.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, NotRequired, Protocol, Required, TypedDict

from .errors import ManifestError

if TYPE_CHECKING:
    from .engine_adapter import EngineAdapter

StageStatus = Literal["pending", "in_progress", "complete", "blocked", "stale"]
TextScope = Literal["editable", "structural", "resource_key", "empty", "out_of_scope"]
CsvLayout = Literal["full", "minimal"]


def check_fields(data: dict[str, Any], contract: type, location: str) -> None:
    """Close a manifest object over its TypedDict fields, including inherited and optional names."""
    allowed = contract.__annotations__.keys()
    if not data.keys() <= allowed:
        unknown = ", ".join(sorted(map(str, data.keys() - allowed)))
        raise ManifestError(f"{location}: unknown fields: {unknown}")


class Record(TypedDict):
    id: str
    kind: str
    offset: int
    length: int
    raw_hex: str
    name: NotRequired[str]
    metadata: NotRequired[dict[str, Any]]
    parameters: NotRequired[dict[str, Any]]
    visible_output: NotRequired[str]
    rendered_text: NotRequired[str]


class TextRecord(Record):
    original_text: str
    translation_draft: str
    translation_final: str
    notes: str
    scope: TextScope
    translation_second: NotRequired[str]
    scope_reason: NotRequired[str]
    speaker: NotRequired[str]
    addressee: NotRequired[str]
    scene: NotRequired[str]
    codec: NotRequired[str]
    byte_limit: NotRequired[int | None]
    locked: NotRequired[bool]


class TextFile(TypedDict):
    file: str
    size: int
    sha256: str
    records: list[Record | TextRecord]
    consumer: NotRequired[dict[str, Any]]


class EffectiveRecord(TextRecord):
    file: str
    effective_text: str
    effective_source: str


class TextManifest(TypedDict):
    format: str
    adapter_id: str
    adapter_version: NotRequired[str]
    files: list[TextFile]
    context: NotRequired[dict[str, Any]]
    translation_imports: NotRequired[list[dict[str, Any]]]


class RunOptions(TypedDict, total=False):
    build_both_emulator_fonts: bool
    translation_subagents: bool
    skip_second_pass_and_review: bool
    allow_runtime_checks: bool
    build_music: bool
    extract_cg: bool
    build_hdi_image: bool
    enable_project_vcs: bool
    font_deployment: Literal["emulator", "embedded"]


class ReviewRequirements(TypedDict, total=False):
    require_two_pass: bool
    require_independent_review: bool
    require_full_read: bool


class TranslationContract(TypedDict):
    text_control_separation: Literal["required"]
    control_merge: Literal["project-adapter-at-build"]
    allow_localized_adaptation: bool | None
    developer_choice_required: bool
    developer_question: str
    source_correspondence: Literal["pending", "source-units", "explicit-mapping"]
    structural_changes: Literal["project-adapter-only"]


class ProjectInfo(TypedDict):
    name: str
    workflow: NotRequired[str]
    created_utc: NotRequired[str]
    run_options: NotRequired[RunOptions]
    translation_options: NotRequired[dict[str, Any]]
    omitted_checks: NotRequired[list[str]]
    completion_scope: NotRequired[str]
    evidence_policy: NotRequired[str]
    version_control: NotRequired[dict[str, Any]]


class Artifact(TypedDict):
    path: str
    bytes: int
    sha256: str
    sources: list[str]
    source_hashes: NotRequired[dict[str, str | None]]
    registered_utc: NotRequired[str]


class Stage(TypedDict):
    status: StageStatus
    evidence: list[str]
    depends_on: NotRequired[list[str]]
    input_hashes: NotRequired[dict[str, str | None]]
    updated_utc: NotRequired[str | None]
    invalidated_reason: NotRequired[str]
    legacy_status: NotRequired[StageStatus]


class ArtifactHistory(TypedDict):
    role: str
    entry: Artifact


class ProjectManifest(TypedDict):
    format: str
    project: ProjectInfo
    artifacts: dict[str, Artifact]
    stages: dict[str, Stage]
    artifact_history: NotRequired[list[ArtifactHistory]]


class AuditChecks(TypedDict):
    encoded_text: bool
    controls: bool
    no_edit_roundtrip: bool


class ReportInput(TypedDict):
    role: str
    path: str
    sha256: str
    file: NotRequired[str]
    order: NotRequired[int]


class FileAudit(TypedDict):
    file: str
    ok: bool
    checks: AuditChecks
    original_sha256: str
    rebuilt_sha256: str
    problems: list[dict[str, Any]]
    source_controls: NotRequired[int]
    rebuilt_controls: NotRequired[int]


class AuditReport(TypedDict, total=False):
    format: Required[str]
    ok: Required[bool]
    checks: Required[AuditChecks]
    files: Required[list[FileAudit]]
    inputs: Required[list[ReportInput]]
    adapter_id: str
    source_fingerprint: str
    effective_text_fingerprint: str
    encoding: str
    font_map_sha256: str | None
    override_sha256: list[str]


class GateResult(TypedDict, total=False):
    ok: Required[bool]
    status: Required[str]
    required: bool
    problems: list[Any]
    inputs: list[ReportInput]
    checks: AuditChecks
    files_checked: int
    path: str
    sha256: str


class ProjectReport(TypedDict, total=False):
    ok: Required[bool]
    ready: Required[bool]
    problems: list[str]
    stale_stages: dict[str, str]
    format: str
    artifacts: int
    stages: int
    op_static: GateResult
    omitted_checks: list[str]
    evidence_policy: str
    stage_checks_skipped: list[str]


class AdapterFactory(Protocol):
    def __call__(self, profile: dict[str, Any], file_entry: TextFile) -> EngineAdapter:
        """Return an adapter for one parsed source entry and its engine profile."""
        ...
