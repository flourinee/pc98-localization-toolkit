# SPDX-License-Identifier: GPL-2.0-only
"""Installer policy and transaction failures. Windows CI also builds the actual upstream libraries."""

import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from helpers import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import garbro_build as gar
import install


class OptionalReaderInstall(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.root / "skills"
        self.enterContext(patch.object(gar, "SUPPORTED", True))

    def install(self, **kwargs):
        return install.install(ROOT, self.target, [gar.SKILL], **kwargs)

    def test_preview_disabled_and_unrelated_selections_never_build(self):
        with patch.object(gar, "build", side_effect=AssertionError("unexpected compilation")):
            preview = self.install(dry_run=True)
            self.assertEqual(preview["garbro"]["status"], "planned")
            self.assertFalse(self.target.exists())
            unrelated = install.install(ROOT, self.root / "font", ["build-pc98-fonts"])
            self.assertEqual(unrelated["garbro"]["status"], "not-selected")
            with patch.object(gar, "SUPPORTED", False):
                self.assertEqual(self.install()["garbro"]["status"], "unsupported")
            self.assertEqual(self.install(garbro="off")["garbro"]["status"], "disabled")
            self.assertTrue(install.verify(self.target)["ok"])

    def test_auto_falls_back_but_required_never_replaces_an_install_on_failure(self):
        with patch.object(gar, "_compiler", side_effect=OSError("missing tools")):
            result = self.install()
            self.assertIn("missing tools", result["garbro"]["warning"])
            self.assertTrue((self.target / gar.SKILL / "scripts/garbro.py").is_file())
            self.assertFalse((self.target / gar.SKILL / "garbro").exists())
            receipt = (self.target / install.RECEIPT).read_bytes()
            with self.assertRaisesRegex(ValueError, "missing tools"):
                self.install(garbro="required")
            self.assertEqual((self.target / install.RECEIPT).read_bytes(), receipt)
            self.assertTrue(install.verify(self.target)["ok"])

    def test_reuse_repair_and_rollback_keep_the_matching_libraries(self):
        def stage(source, work, lock):
            folder = work / "garbro"
            folder.mkdir()
            for dll in gar.LIBRARIES:
                (folder / dll).write_text("fixture", encoding="utf8")
            return folder, {"source": "fixture"}

        with patch.object(gar, "build", side_effect=stage) as build:
            self.assertEqual(self.install()["garbro"]["status"], "built")
            for preview in (True, False):
                result = self.install(dry_run=preview)
                self.assertEqual(result["garbro"]["status"], "reused")
                self.assertEqual(result["updated_components"], [])
            self.assertEqual(build.call_count, 1)
            dll = self.target / gar.SKILL / "garbro/GameRes.dll"
            self.assertTrue(self.install(garbro="off", dry_run=True)["remove_garbro"])
            original = (self.target / install.RECEIPT).read_bytes()
            with patch.object(install, "write_json", side_effect=OSError("disk full")), self.assertRaises(OSError):
                self.install(garbro="off")
            self.assertEqual(original, (self.target / install.RECEIPT).read_bytes())
            self.assertEqual(dll.read_bytes(), b"fixture")
            dll.write_bytes(b"changed")
            self.assertEqual(install.verify(self.target)["changed_skills"], [gar.SKILL])
            with self.assertRaisesRegex(ValueError, "installed skills changed"):
                self.install()
            self.assertEqual(self.install(replace=True)["garbro"]["status"], "built")
            self.assertEqual(dll.read_bytes(), b"fixture")
            install.uninstall(self.target)
            self.assertFalse(dll.exists())

    def test_input_hash_drift_stops_before_build_and_never_extracts_unknown_files(self):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as archive:
            archive.writestr("snapshot/GameRes/GameRes.csproj", "changed")
        with self.assertRaisesRegex(ValueError, "哈希"):
            gar._extract_sources(payload.getvalue(), "snapshot/", self.root / "src", "0" * 64)
        self.assertFalse((self.root / "src").exists())
        with (
            patch.object(gar, "_fetch", return_value=b"changed"),
            patch.object(os, "environ", dict(os.environ, NUGET_PACKAGES=str(self.root))),
        ):
            with self.assertRaisesRegex(ValueError, "NuGet"):
                gar._package(json.loads(gar.LOCK.read_bytes())["packages"][0], self.root, self.root)
        self.assertFalse((self.root / "packages").exists())
