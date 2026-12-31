# SPDX-License-Identifier: GPL-2.0-only
"""Project adapters execute with normal dataclass imports and isolated helpers."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/build-pc98-release/scripts"))
import helpers as suite


class AdapterIsolationTests(unittest.TestCase):
    def test_factory_programming_error_propagates_directly_and_cleans_modules(self):
        with tempfile.TemporaryDirectory() as temporary:
            master, source, rebuilt, profile_path = self.make_project(Path(temporary) / "broken factory", "one")
            adapter = source / "adapter.py"
            adapter.write_text(
                adapter.read_text(encoding="utf-8")
                + '\ndef create_adapter(profile, file_entry):\n    raise TypeError("factory contract bug")\n',
                encoding="utf-8",
            )
            profile = suite.tm.read_json(profile_path)
            for role in ("adapter", "op_spec"):
                profile[role]["sha256"] = suite.tm.digest(adapter.read_bytes())
            suite.dump(profile_path, profile)
            before = set(sys.modules)
            with self.assertRaisesRegex(TypeError, "factory contract bug"):
                suite.op_audit.audit(master, source, rebuilt, profile_path)
            self.assertNotIn("project_helper", set(sys.modules) - before)

    def make_project(self, root, marker, fail=False):
        root.mkdir()
        data = suite.fixture(root)
        master = suite.dump(root / "master.json", data)
        helper = root / "project_helper.py"
        helper.write_text("MARKER = " + repr(marker) + "\n", encoding="utf-8")
        adapter = root / "adapter.py"
        source = (ROOT / "tests/op_test_fixture.py").read_text(encoding="utf-8")
        source = (
            "from __future__ import annotations\nfrom dataclasses import dataclass\n"
            "from project_helper import MARKER\n@dataclass\nclass Config:\n    marker: str\n" + source
        )
        source += (
            "\noriginal_factory = create_adapter\ndef create_adapter(profile, file_entry):\n"
            '    if Config(MARKER).marker != profile["expected_marker"]:\n'
            '        raise ValueError("wrong project helper")\n'
            '    print("adapter progress is not the result protocol")\n'
            "    return original_factory(profile, file_entry)\n"
        )
        if fail:
            source += '\nraise ValueError("broken adapter import")\n'
        adapter.write_text(source, encoding="utf-8")
        profile = suite.dump(
            root / "profile.json",
            {
                "format": suite.op_audit.PROFILE_FORMAT,
                "adapter_id": data["adapter_id"],
                "encoding": "utf-8",
                "expected_marker": marker,
                "adapter": {"path": adapter.name, "sha256": suite.tm.digest(adapter.read_bytes())},
                "op_spec": {"path": adapter.name, "sha256": suite.tm.digest(adapter.read_bytes())},
                "dependencies": [{"path": helper.name, "sha256": suite.tm.digest(helper.read_bytes())}],
            },
        )
        return master, root, root, profile

    def test_host_helper_and_cli_report_remain_isolated(self):
        with tempfile.TemporaryDirectory() as temporary:
            args = self.make_project(Path(temporary) / "project", "local")
            helper = ModuleType("project_helper")
            setattr(helper, "MARKER", "host")
            with patch.dict(sys.modules, {"project_helper": helper}):
                self.assertTrue(suite.op_audit.audit(*args)["ok"])
                self.assertIs(sys.modules["project_helper"], helper)
            master, source, rebuilt, profile = args
            script = ROOT / "skills/build-pc98-text-toolchain/scripts/audit_ops.py"
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(script),
                    "--manifest",
                    str(master),
                    "--source-root",
                    str(source),
                    "--rebuilt-root",
                    str(rebuilt),
                    "--profile",
                    str(profile),
                    "--report",
                    str(source / "report.json"),
                ],
                capture_output=True,
                check=True,
            )
            self.assertTrue(json.loads(result.stdout)["ok"])
            self.assertIn(b"adapter progress", result.stderr)

    def test_multiple_projects_and_failed_import_do_not_pollute_the_caller(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = self.make_project(root / "first project", "first")
            failed = self.make_project(root / "broken", "broken", fail=True)
            second = self.make_project(root / "second 演示", "second")
            before = set(sys.modules)
            self.assertTrue(suite.op_audit.audit(*first)["ok"])
            with self.assertRaisesRegex(ValueError, "broken adapter import"):
                suite.op_audit.audit(*failed)
            result = suite.op_audit.audit(*second)
            self.assertTrue(result["ok"], result)
            self.assertNotIn("project_helper", set(sys.modules) - before)
            self.assertTrue(suite.op_audit.audit(*first)["ok"])

    def test_direct_loader_registers_annotations_and_restores_failed_modules(self):
        with tempfile.TemporaryDirectory() as temporary:
            adapter = Path(temporary) / "adapter.py"
            adapter.write_text(
                "from __future__ import annotations\nfrom dataclasses import dataclass\n"
                "@dataclass\nclass Config:\n    width: int = 7\n"
                "def create_adapter(profile, file_entry):\n    return Config()\n",
                encoding="utf-8",
            )
            before = sys.path[:]
            factory = suite.op_audit.load_factory(adapter)
            self.assertEqual(getattr(factory({}, dict(file="test", size=0, sha256="0" * 64, records=[])), "width"), 7)
            name = factory.__module__
            previous = sys.modules[name]
            adapter.write_text('raise ValueError("import failed")\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "import failed"):
                suite.op_audit.load_factory(adapter)
            self.assertIs(sys.modules[name], previous)
            self.assertEqual(sys.path, before)
            sys.modules.pop(name)


if __name__ == "__main__":
    unittest.main()
