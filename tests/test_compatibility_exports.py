# SPDX-License-Identifier: GPL-2.0-only
"""Historical flat imports must resolve to the shared implementation."""

import ast
import importlib
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SKILLS = Path(__file__).resolve().parents[1] / "skills"
FACADES = {
    "pc98-runtime/pc98_options.py": ("options", "configured_args", "read_json"),
    "build-pc98-fonts/scripts/font_sources.py": ("font_sources", "load_profile", "sha"),
    "build-pc98-release/scripts/project_manifest.py": ("project_manifest", "atomic_json", "verify"),
    "build-pc98-release/scripts/project_vcs.py": ("project_vcs", "checkpoint", "ensure"),
    "build-pc98-text-toolchain/scripts/audit_ops.py": ("audit_ops", "audit", "load_factory"),
    "build-pc98-text-toolchain/scripts/engine_adapter.py": ("engine_adapter", "EngineAdapter", "AdapterError"),
    "build-pc98-text-toolchain/scripts/text_manifest.py": ("text_manifest", "digest", "import_view"),
    "localize-game-text-two-pass/scripts/audit_localization.py": ("audit_localization", "load_map", "audit_rows"),
    "localize-game-text-two-pass/scripts/audit_review_ledger.py": ("audit_review_ledger", "audit", "load_ledger"),
    "localize-game-text-two-pass/scripts/text_structure.py": ("text_structure", "split_text", "restore_text"),
}


class FlatImports(unittest.TestCase):
    def test_compatibility_exports_are_explicit_and_identical(self):
        for relative, (module, *required) in FACADES.items():
            with self.subTest(path=relative), patch.object(sys, "path", [str(SKILLS / "pc98-runtime"), *sys.path]):
                runtime = importlib.import_module("pc98_toolkit." + module)
                facade = runpy.run_path(str(SKILLS / relative))
                exports = facade["__all__"]
                self.assertEqual(len(exports), len(set(exports)))
                self.assertTrue(set(required) <= set(exports))
                for name in exports:
                    self.assertIs(facade[name], getattr(runtime, name))
                tree = ast.parse((SKILLS / relative).read_text("utf8"))
                self.assertFalse(any(alias.name == "*" for alias in ast.walk(tree) if isinstance(alias, ast.alias)))
