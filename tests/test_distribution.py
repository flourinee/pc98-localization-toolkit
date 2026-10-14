# SPDX-License-Identifier: GPL-2.0-only
"""Installer, release and portable-layout regression tests."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bundle
import build_release
import install
import validate

def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def fixture(root):
    source = root / "source"
    source.mkdir()
    (source / "VERSION").write_text("0.1.0\n", encoding="ascii")
    dump(source / "toolkit.json", {"format": "pc98-skill-bundle-v1", "version": "0.1.0", "skills": [
        {"name": "alpha", "requires": ["beta"]}, {"name": "beta", "requires": []},
    ]})
    for name in ("alpha", "beta"):
        folder = source / "skills" / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: " + name + "\ndescription: Synthetic fixture.\n---\n", encoding="utf-8")
    return source

class InstallerTests(unittest.TestCase):
    def test_dry_run_and_dependency_closure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "installed skills"
            result = install.install(source, target, ["alpha"], dry_run=True)
            self.assertEqual(result["skills"], ["alpha", "beta"])
            self.assertFalse(target.exists())
            self.assertFalse(install.backup_base(target).exists())
    def test_install_verify_and_restore_originals(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "中文 skills"
            (target / "alpha").mkdir(parents=True)
            (target / "alpha" / "old.txt").write_text("user original", encoding="utf-8")
            (target / "unrelated").mkdir()
            (target / "unrelated" / "keep.txt").write_text("keep", encoding="utf-8")
            with self.assertRaises(ValueError):
                install.install(source, target)
            install.install(source, target, replace=True)
            self.assertTrue(install.verify(target)["ok"])
            install.uninstall(target)
            self.assertEqual((target / "alpha" / "old.txt").read_text(), "user original")
            self.assertFalse((target / "beta").exists())
            self.assertEqual((target / "unrelated" / "keep.txt").read_text(), "keep")
    def test_modified_files_require_explicit_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "skills"
            install.install(source, target)
            (target / "alpha" / "user.txt").write_text("valuable change")
            self.assertFalse(install.verify(target)["ok"])
            with self.assertRaises(ValueError):
                install.uninstall(target)
            result = install.uninstall(target, force=True)
            self.assertEqual((Path(result["backup"]) / "uninstalled" / "alpha" / "user.txt").read_text(), "valuable change")
    def test_update_and_selection_conflict(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "skills"
            install.install(source, target)
            (source / "skills" / "alpha" / "new.txt").write_text("new")
            install.install(source, target)
            self.assertTrue((target / "alpha" / "new.txt").exists())
            with self.assertRaises(ValueError):
                install.install(source, target, ["beta"])
    def test_failed_receipt_write_rolls_back(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "skills"
            (target / "alpha").mkdir(parents=True)
            (target / "alpha" / "old.txt").write_text("original")
            with patch.object(install, "write_json", side_effect=OSError("simulated write failure")):
                with self.assertRaises(OSError):
                    install.install(source, target, replace=True)
            self.assertEqual((target / "alpha" / "old.txt").read_text(), "original")
            self.assertFalse((target / "beta").exists())
    def test_dependency_cycles_and_source_target_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            with self.assertRaises(ValueError):
                install.install(source, source / "skills")
            data = bundle.read_json(source / "toolkit.json")
            data["skills"][1]["requires"] = ["alpha"]
            dump(source / "toolkit.json", data)
            with self.assertRaises(ValueError):
                bundle.load_bundle(source)

class PublicBundleTests(unittest.TestCase):
    def test_public_structure_and_licenses(self):
        result = validate.validate(ROOT)
        self.assertTrue(result["ok"], result["problems"])
        self.assertEqual(result["skills"], 12)
        self.assertTrue((ROOT / "tests" / "fixtures" / "fonts" / "boutique9" / "BoutiqueBitmap9x9.ttf").is_file())
    def test_release_is_reproducible_complete_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = build_release.build(ROOT, root / "one")
            second = build_release.build(ROOT, root / "two")
            self.assertEqual(first["sha256"], second["sha256"])
            self.assertTrue(build_release.verify(first["archive"])["ok"])
            changed = root / "changed.zip"
            with zipfile.ZipFile(first["archive"]) as source, zipfile.ZipFile(changed, "w") as output:
                for info in source.infolist():
                    data = source.read(info.filename)
                    if info.filename.endswith("/README.md"):
                        data += b"changed"
                    output.writestr(info, data)
            with self.assertRaises(ValueError):
                build_release.verify(changed)

if __name__ == "__main__":
    unittest.main()
