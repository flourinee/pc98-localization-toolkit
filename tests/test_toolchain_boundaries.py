# SPDX-License-Identifier: GPL-2.0-only
"""Dependencies between the standalone readers, adapters and source packagers stay one-way."""

import ast
from pathlib import Path
import unittest

import subprocess
import sys
import tempfile

from helpers import SKILLS, fixture_font, skill


def internal_edges(directory: Path) -> dict[str, set[str]]:
    graph = {}
    paths = list(directory.glob("*.py"))
    local = {p.stem for p in paths}
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module.split(".")[-1])
                else:
                    imports.update(alias.name for alias in node.names)
            elif isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[-1] for alias in node.names)
        graph[path.stem] = imports & local
    return graph


def reaches(graph, source, target):
    pending = [source]
    seen = set()
    while pending:
        item = pending.pop()
        seen.add(item)
        pending.extend(graph[item] - seen)
    return target in seen


class DependencyBoundaries(unittest.TestCase):
    def test_no_reverse_dependencies_including_nested_imports(self):
        for directory, source, target in (
            ("pc98-runtime/pc98_toolkit", "static_adapter", "relocation"),
            ("build-pc98-ne-toolchain/scripts", "ne_strings", "ne_format"),
            ("build-pc98-release/scripts", "package_font_sources", "package_gpl_release"),
        ):
            graph = internal_edges(SKILLS / directory)
            self.assertIn(source, graph)
            self.assertIn(target, graph)
            self.assertFalse(reaches(graph, source, target), f"{source} reaches {target}")

    def test_manifest_only_font_package_contains_shared_copy_helper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            profile, _, _ = fixture_font(root, multi=True)
            output = root / "release"
            packager = skill("build-pc98-release", "package_font_sources")
            result = packager.stage(profile, SKILLS / "build-pc98-fonts", output)
            self.assertTrue(result["ok"])
            source = output / "source"
            self.assertTrue((source / "pc98_toolkit/font_package.py").is_file())
            code = """
import sys
sys.path.insert(0, sys.argv[1])
import package_gpl_release
from pc98_toolkit import font_package
assert package_gpl_release.ReleaseError is font_package.ReleaseError
"""
            subprocess.run([sys.executable, "-I", "-B", "-c", code, str(source)], check=True)
