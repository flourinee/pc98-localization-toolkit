#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility entry point; implementation lives in the shared runtime."""

from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.io import CLI_ERRORS, atomic_json, digest, fingerprint, read_json
from pc98_toolkit.options import (
    CONFIG_FORMAT,
    FONT_DEPLOYMENTS,
    LOCALIZED_ADAPTATION_QUESTION,
    PROJECT_FORMAT,
    PROJECT_VCS_STATE,
    REVIEW_REQUIREMENTS,
    RUN_OPTION_KEYS,
    SKILLS,
    TRANSLATION_OPTION_KEYS,
    ConfiguredParser,
    catalog,
    configured_args,
    execution_plan,
    inherit,
    main,
    project_catalog,
    project_vcs_enabled,
    resolve,
    resolve_one,
    translation_contract,
    validate_project_options,
    validate_review_options,
    validate_run_options,
    validate_value,
)

__all__ = [
    "CLI_ERRORS",
    "CONFIG_FORMAT",
    "FONT_DEPLOYMENTS",
    "LOCALIZED_ADAPTATION_QUESTION",
    "PROJECT_FORMAT",
    "PROJECT_VCS_STATE",
    "REVIEW_REQUIREMENTS",
    "RUN_OPTION_KEYS",
    "SKILLS",
    "TRANSLATION_OPTION_KEYS",
    "ConfiguredParser",
    "ToolkitError",
    "atomic_json",
    "catalog",
    "configured_args",
    "digest",
    "execution_plan",
    "fingerprint",
    "inherit",
    "main",
    "project_catalog",
    "project_vcs_enabled",
    "read_json",
    "resolve",
    "resolve_one",
    "translation_contract",
    "validate_project_options",
    "validate_review_options",
    "validate_run_options",
    "validate_value",
]

if __name__ == "__main__":
    raise SystemExit(main())
