#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point; implementation lives in the shared runtime."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit import engine_adapter as engine
from pc98_toolkit import report_logs
from pc98_toolkit import text_manifest as tm
from pc98_toolkit.audit_ops import (
    CHECKS,
    FORMAT,
    PROFILE_FORMAT,
    PROFILE_ROLES,
    audit,
    effective_projection,
    input_record,
    load_factory,
    load_profile,
    load_report,
    main,
    source_matches,
    validate_project_report,
    validate_report,
)
from pc98_toolkit.contracts import AdapterFactory, AuditReport, GateResult, ReportInput, TextFile, TextManifest
from pc98_toolkit.errors import ToolkitError, require
from pc98_toolkit.io import CLI_ERRORS, sha256_file
from pc98_toolkit.options import configured_args
from pc98_toolkit.static_interpreter import relative

__all__ = [
    "AdapterFactory",
    "AuditReport",
    "CHECKS",
    "CLI_ERRORS",
    "FORMAT",
    "GateResult",
    "PROFILE_FORMAT",
    "PROFILE_ROLES",
    "ReportInput",
    "TextFile",
    "TextManifest",
    "ToolkitError",
    "audit",
    "configured_args",
    "effective_projection",
    "engine",
    "input_record",
    "load_factory",
    "load_profile",
    "load_report",
    "main",
    "relative",
    "report_logs",
    "require",
    "sha256_file",
    "source_matches",
    "tm",
    "validate_project_report",
    "validate_report",
]

if __name__ == "__main__":
    raise SystemExit(main())
