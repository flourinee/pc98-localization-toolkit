# SPDX-License-Identifier: GPL-2.0-only
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bundle
import check_quality


class InstallationInventory(unittest.TestCase):
    def test_ignore_runtime_cache_even_on_a_fresh_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "runtime.py").write_text("# installable\n", encoding="utf8")
            cache = root / "__pycache__"
            cache.mkdir()
            (cache / "notes.txt").write_text("cache metadata", encoding="utf8")
            inventory = bundle.inventory(root, deployment_source=True)
            self.assertEqual(inventory, {"runtime.py": bundle.sha256(root / "runtime.py")})

    def test_quality_groups_ignore_absent_optional_components(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "scripts" / "command.py").touch()
            with (
                patch.object(check_quality, "ROOT", root),
                patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as run,
            ):
                self.assertEqual(check_quality.main(), 0)
                groups = [c.args[0] for c in run.call_args_list if "--check-untyped-defs" in c.args[0]]
                self.assertEqual(len(groups), 1)
                self.assertEqual(Path(groups[0][-1]), Path("scripts/command.py"))
