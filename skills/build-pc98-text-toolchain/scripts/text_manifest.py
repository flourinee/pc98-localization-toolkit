#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point; implementation lives in the shared runtime."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.binary import check_int
from pc98_toolkit.binary import safe_relative_posix as safe_relative
from pc98_toolkit.contracts import CsvLayout, EffectiveRecord, TextFile, TextManifest, TextRecord, check_fields
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.io import CLI_ERRORS, atomic_csv, digest, fingerprint, publish_directory, read_json
from pc98_toolkit.options import configured_args, project_vcs_enabled
from pc98_toolkit.text_manifest import (
    EDITABLE,
    FIELDS,
    FIXED,
    FORMAT,
    LEGACY_EDITABLE,
    MINIMAL_FIELDS,
    MINIMAL_FORMAT,
    SCOPES,
    TRANSLATION_FIELDS,
    atomic_json,
    create,
    effective_records,
    export_views,
    import_view,
    load,
    main,
    migrate,
    minimal_identity_path,
    row_for,
    source_file,
    source_projection,
    text_records,
    validate,
)

__all__ = [
    "CLI_ERRORS",
    "CsvLayout",
    "EDITABLE",
    "EffectiveRecord",
    "FIELDS",
    "FIXED",
    "FORMAT",
    "LEGACY_EDITABLE",
    "MINIMAL_FIELDS",
    "MINIMAL_FORMAT",
    "SCOPES",
    "TRANSLATION_FIELDS",
    "TextFile",
    "TextManifest",
    "TextRecord",
    "ToolkitError",
    "atomic_csv",
    "atomic_json",
    "check_fields",
    "check_int",
    "configured_args",
    "create",
    "digest",
    "effective_records",
    "export_views",
    "fingerprint",
    "import_view",
    "load",
    "main",
    "migrate",
    "minimal_identity_path",
    "project_vcs_enabled",
    "publish_directory",
    "read_json",
    "row_for",
    "safe_relative",
    "source_file",
    "source_projection",
    "text_records",
    "validate",
]

if __name__ == "__main__":
    raise SystemExit(main())
