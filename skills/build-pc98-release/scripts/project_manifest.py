#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point; implementation lives in the shared runtime."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit import audit_ops as op_static
from pc98_toolkit import report_logs, text_manifest
from pc98_toolkit.contracts import (
    Artifact,
    ArtifactHistory,
    GateResult,
    ProjectInfo,
    ProjectManifest,
    ProjectReport,
    RunOptions,
    Stage,
    StageStatus,
    check_fields,
)
from pc98_toolkit.errors import ManifestError, ToolkitError
from pc98_toolkit.io import CLI_ERRORS, atomic_json, digest, read_json, sha256_file
from pc98_toolkit.options import RUN_OPTION_KEYS, TRANSLATION_OPTION_KEYS, configured_args, validate_project_options
from pc98_toolkit.project_manifest import (
    DEPENDENCIES,
    FORMAT,
    LEGACY,
    STATUSES,
    WORKFLOWS,
    add_artifact,
    add_artifacts,
    create,
    current_hashes,
    evidence_roles,
    graph,
    invalidate,
    load,
    main,
    migrate,
    now,
    op_gate,
    resolve_artifact,
    selected_dependencies,
    set_stage,
    sha256,
    validate_graph,
    validate_shape,
    verify,
)
from pc98_toolkit.project_vcs import ensure as ensure_project_vcs

__all__ = [
    "Artifact",
    "ArtifactHistory",
    "CLI_ERRORS",
    "DEPENDENCIES",
    "FORMAT",
    "GateResult",
    "LEGACY",
    "ManifestError",
    "ProjectInfo",
    "ProjectManifest",
    "ProjectReport",
    "RUN_OPTION_KEYS",
    "RunOptions",
    "STATUSES",
    "Stage",
    "StageStatus",
    "TRANSLATION_OPTION_KEYS",
    "ToolkitError",
    "WORKFLOWS",
    "add_artifact",
    "add_artifacts",
    "atomic_json",
    "check_fields",
    "configured_args",
    "create",
    "current_hashes",
    "digest",
    "ensure_project_vcs",
    "evidence_roles",
    "graph",
    "invalidate",
    "load",
    "main",
    "migrate",
    "now",
    "op_gate",
    "op_static",
    "read_json",
    "report_logs",
    "resolve_artifact",
    "selected_dependencies",
    "set_stage",
    "sha256",
    "sha256_file",
    "text_manifest",
    "validate_graph",
    "validate_project_options",
    "validate_shape",
    "verify",
]

if __name__ == "__main__":
    raise SystemExit(main())
