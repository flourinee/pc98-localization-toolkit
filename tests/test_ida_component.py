# SPDX-License-Identifier: GPL-2.0-only
"""Verify the independent IDA component is included as source, with its own license."""
import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from helpers import ROOT, tool

bundle = tool(ROOT / "scripts", "bundle")

COMPONENT = ROOT / "components/ida-mcp"


class IdaComponentTests(unittest.TestCase):
    def test_source_bundle_includes_local_variant_license_and_provenance(self):
        data = bundle.load_bundle(ROOT)
        descriptor = next(item for item in data["source_components"] if item["name"] == "ida-mcp")
        self.assertEqual(descriptor["license"], "GPL-3.0-only")
        info = bundle.read_json(COMPONENT / "UPSTREAM.json")
        self.assertEqual(info["upstream"]["revision"], "51537db72f5f792c57983ff4badae58f63a8e06a")
        self.assertIn("ida_mcp/registry_routes.py", info["local_modified_files"])
        self.assertIn("test/test_multi_instance.py", info["local_added_files"])
        for name in info["local_modified_files"] + info["local_added_files"]:
            self.assertTrue((COMPONENT / name).is_file(), name)
        files = {path.relative_to(ROOT).as_posix() for path in bundle.source_files(ROOT)}
        for name in ("LICENSE", "UPSTREAM.json", "LOCAL_CHANGES.md", "ida_mcp.py", "ida_mcp/registry_routes.py",
                     "test/test_multi_instance.py", "test/samples/simple.c", "run_offline_tests.py"):
            self.assertIn("components/ida-mcp/" + name, files)
        self.assertNotIn("components/ida-mcp/test/samples/simple.exe", files)
        self.assertFalse((COMPONENT / ".git").exists())

    def test_generated_component_files_and_private_runtime_artifacts_are_not_bundled(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            component = root / "components/sample"
            names = ("main.py", "LICENSE", ".artifacts/api_logs/private.json", "test/samples/sample.exe",
                     "dist/plugin.zip", "__pycache__/main.pyc", ".git/config", ".venv-test/site.py", ".env")
            for name in names:
                path = component / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b"fixture")
            selected = {path.relative_to(component).as_posix() for path in bundle.source_files(root)}
            self.assertEqual(selected, {"main.py", "LICENSE"})
            self.assertTrue((component / ".artifacts/api_logs/private.json").exists())

    def test_hcli_archive_contains_local_notices_and_is_reproducible(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outputs = [root / "one.zip", root / "two.zip"]
            for path in outputs:
                result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(COMPONENT / "scripts/package_hcli.py"),
                                         "--output", str(path)], capture_output=True, encoding="utf-8", cwd=COMPONENT)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(outputs[0].read_bytes(), outputs[1].read_bytes())
            with zipfile.ZipFile(outputs[0]) as archive:
                self.assertEqual(archive.read("LICENSE"), (COMPONENT / "LICENSE").read_bytes())
                for name in ("LOCAL_CHANGES.md", "UPSTREAM.json", "USAGE.zh-CN.md", "ida_mcp/registry_routes.py"):
                    self.assertEqual(archive.read(name), (COMPONENT / name).read_bytes())
                self.assertEqual(json.loads(archive.read("ida-plugin.json"))["plugin"]["license"], "GPL-3.0-only")
                self.assertFalse(any(name.endswith((".exe", ".idb", ".i64")) for name in archive.namelist()))

    def test_offline_test_selection_excludes_live_gateway_fixtures(self):
        selections = bundle.read_json(COMPONENT / "offline-tests.json")["nodes"]
        self.assertTrue(selections)
        self.assertEqual(len(selections), len(set(selections)))
        for selection in selections:
            parts = selection.split("::")
            tree = ast.parse((COMPONENT / parts[0]).read_text(encoding="utf-8"))
            current = tree
            for name in parts[1:]:
                current = next(node for node in current.body if getattr(node, "name", None) == name)
            tests = [node for node in ast.walk(current) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")]
            self.assertTrue(tests, selection)
            for node in tests:
                args = {arg.arg for arg in node.args.args}
                self.assertFalse(args & {"tool_caller", "instance_port", "gateway_internal_available", "gateway_proxy_available"}, selection)
