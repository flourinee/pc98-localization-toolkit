# SPDX-License-Identifier: GPL-2.0-only
"""Opt-in in-process tests. Normal test_*.py discovery remains authoritative."""

import unittest

# Use a class when its module also contains process or service integration tests.
# Listing names here avoids importing all CLI, emulator and deployment fixtures.
FAST_SUITES = (
    "test_alice_archives",
    "test_alice_pms",
    "test_alice_qnt",
    "test_alice_vsp",
    "test_audit_regressions",
    "test_batch_registration",
    "test_coverage_runtime_audits",
    "test_coverage_runtime_engine",
    "test_coverage_runtime_media",
    "test_coverage_runtime_ne",
    "test_coverage_runtime_routes",
    "test_coverage_runtime_text",
    "test_disc_v4",
    "test_guides",
    "test_incremental_targets",
    "test_input_impact",
    "test_layout_windows",
    "test_linked_pages",
    "test_manifest_targets",
    "test_migration_indexes",
    "test_model_selection",
    "test_native_binary",
    "test_native_selection",
    "test_op_static.OpAdapterTests",
    "test_page_links",
    "test_relocation",
    "test_relocation_reuse",
    "test_routes",
    "test_save_pages.SlotProtection",
    "test_saves",
    "test_schema_contracts",
    "test_spec_text",
    "test_state_exploration",
    "test_targets",
    "test_trace_view",
    "test_vm_reuse",
    "test_voice_visits",
    "test_voices",
)


def load_tests(loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None) -> unittest.TestSuite:
    for name in FAST_SUITES:
        selected = loader.loadTestsFromName(name)
        if not selected.countTestCases():
            raise ValueError(f"Empty fast suite: {name}")
        tests.addTests(selected)
    return tests
