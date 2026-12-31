# SPDX-License-Identifier: GPL-2.0-only
"""Installer, release and portable-layout regression tests."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_release
import bundle
import install
import validate

from helpers import distribution_fixture as fixture
from helpers import dump


class InstallerTests(unittest.TestCase):
    def test_dry_run_and_dependency_closure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "installed skills"
            result = install.install(source, target, ["alpha"], dry_run=True)
            self.assertEqual(result["skills"], ["alpha", "beta"])
            self.assertFalse(target.exists())
            self.assertEqual(list(root.glob(".pc98-install-*")), [])

    def test_install_verify_and_uninstall_without_archives(self):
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
            self.assertFalse((target / "alpha" / "old.txt").exists())
            receipt = install.receipt_for(target)
            self.assertEqual(receipt["format"], "pc98-toolkit-install-v2")
            self.assertNotIn("originals", receipt)
            self.assertEqual(list(root.glob(".pc98-install-*")), [])
            install.uninstall(target)
            self.assertFalse((target / "alpha").exists())
            self.assertFalse((target / "beta").exists())
            self.assertEqual((target / "unrelated" / "keep.txt").read_text(), "keep")
            self.assertFalse((root / "pc98-toolkit-backups").exists())
            self.assertEqual(list(root.glob(".pc98-install-*")), [])

    def test_only_runtime_files_are_deployed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, target = fixture(root), root / "installed"
            for name in ("test_sample.py", "op_test_fixture.py", "requirements-test.txt"):
                (source / "skills/alpha" / name).write_text("test")
            install.install(source, target)
            self.assertEqual(set(install.receipt_for(target)["installed"]["alpha"]), {"SKILL.md"})
            self.assertTrue(install.verify(target)["ok"])

    def test_modified_files_require_explicit_discard(self):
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
            self.assertNotIn("backup", result)
            self.assertFalse((target / "alpha").exists())
            self.assertEqual(list(root.glob(".pc98-install-*")), [])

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

    def test_additive_install_keeps_existing_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "skills"
            install.install(source, target)
            data = bundle.read_json(source / "toolkit.json")
            data["skills"].append({"name": "gamma", "requires": []})
            dump(source / "toolkit.json", data)
            (source / "skills/gamma").mkdir()
            (source / "skills/gamma/SKILL.md").write_text("# Synthetic new module\n", encoding="utf-8")
            install.install(source, target)
            self.assertEqual(set(install.receipt_for(target)["installed"]), {"alpha", "beta", "gamma"})
            self.assertTrue(install.verify(target)["ok"])
            self.assertFalse((root / "pc98-toolkit-backups").exists())

    def test_update_skips_unchanged_locked_components_and_noop_replacement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "skills"
            install.install(source, target)
            (source / "skills/alpha/new.txt").write_text("new", encoding="utf-8")
            rename = Path.rename

            def reject_unchanged(path, destination):
                if (
                    path.resolve() == (target / "beta").resolve()
                    or Path(destination).resolve() == (target / "beta").resolve()
                ):
                    raise OSError("unchanged beta is open in another program")
                return rename(path, destination)

            with patch.object(Path, "rename", reject_unchanged):
                result = install.install(source, target)
            self.assertEqual(result["updated_components"], ["alpha"])
            self.assertEqual((target / "alpha/new.txt").read_text(), "new")
            self.assertTrue(install.verify(target)["ok"])
            with patch.object(Path, "rename", side_effect=OSError("no component should move")):
                result = install.install(source, target)
            self.assertEqual(result["updated_components"], [])
            self.assertTrue(install.verify(target)["ok"])
            (source / "skills/beta/new.txt").write_text("blocked", encoding="utf-8")
            with patch.object(Path, "rename", reject_unchanged), self.assertRaisesRegex(OSError, "open"):
                install.install(source, target)
            self.assertTrue(install.verify(target)["ok"])
            self.assertEqual(list(root.glob(".pc98-install-*")), [])

    def test_failed_incremental_receipt_restores_changed_components_and_previous_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "skills"
            install.install(source, target)
            previous = (target / install.RECEIPT).read_bytes()
            (source / "skills/alpha/new.txt").write_text("new", encoding="utf-8")
            with patch.object(install, "write_json", side_effect=OSError("simulated receipt failure")):
                with self.assertRaises(OSError):
                    install.install(source, target)
            self.assertEqual((target / install.RECEIPT).read_bytes(), previous)
            self.assertFalse((target / "alpha/new.txt").exists())
            self.assertTrue(install.verify(target)["ok"])
            self.assertEqual(list(root.glob(".pc98-install-*")), [])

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
            self.assertEqual(list(root.glob(".pc98-install-*")), [])

    def test_legacy_receipt_removal_does_not_depend_on_or_restore_archives(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "skills"
            install.install(source, target)
            receipt = bundle.read_json(target / install.RECEIPT)
            receipt["format"] = "pc98-toolkit-install-v1"
            receipt["originals"] = {"alpha": {"path": str(root / "missing-old-copy"), "files": {}}, "beta": None}
            dump(target / install.RECEIPT, receipt)
            self.assertTrue(install.verify(target)["ok"])
            install.uninstall(target)
            self.assertFalse((target / "alpha").exists())
            self.assertFalse((target / install.RECEIPT).exists())

    def test_failed_uninstall_restores_current_deployment(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)
            target = root / "skills"
            install.install(source, target)
            rename = Path.rename

            def failing_rename(path, destination):
                if path.resolve() == (target / "beta").resolve():
                    raise OSError("simulated locked directory")
                return rename(path, destination)

            with patch.object(Path, "rename", failing_rename), self.assertRaises(OSError):
                install.uninstall(target)
            self.assertTrue(install.verify(target)["ok"])
            self.assertEqual(list(root.glob(".pc98-install-*")), [])

    def test_receipt_records_actual_git_revision_and_dirty_state(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = fixture(root)

            def git(*args):
                result = subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True, check=True)
                return result.stdout.strip()

            git("init", "-q")
            git("add", ".")
            git(
                "-c",
                "user.name=Toolkit Test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "Fixture",
            )
            target = root / "skills"
            install.install(source, target)
            self.assertEqual(
                install.verify(target)["source_git"], {"revision": git("rev-parse", "HEAD"), "dirty": False}
            )
            local = source / "local-deployment"
            install.install(source, local)
            self.assertEqual(
                install.verify(local)["source_git"], {"revision": git("rev-parse", "HEAD"), "dirty": False}
            )
            install.uninstall(local)
            (source / "skills/alpha/edited.txt").write_text("new revision input", encoding="utf-8")
            install.install(source, target)
            self.assertFalse(install.verify(target)["source_git"]["dirty"])
            (source / "skills/alpha/SKILL.md").write_text("tracked edit")
            install.install(source, target)
            self.assertTrue(install.verify(target)["source_git"]["dirty"])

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
        self.assertEqual(result["skills"], 14)
        self.assertTrue((ROOT / "tests" / "fixtures" / "fonts" / "boutique9" / "BoutiqueBitmap9x9.ttf").is_file())

    def test_release_is_reproducible_complete_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            checkout = root / "source"
            for path in bundle.source_files(ROOT):
                destination = checkout / path.relative_to(ROOT)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, destination)
            bundle.git_command(checkout, "init", "-q")
            bundle.git_command(checkout, "add", ".")
            bundle.git_command(
                checkout,
                "-c",
                "user.name=Toolkit Test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "Test source snapshot",
            )
            # Simulate a pinned submodule without network access or plugin dependencies.
            commit = bundle.git_command(checkout, "rev-parse", "HEAD").stdout.decode().strip()
            submodules = {"components/ida-mcp": "ida_mcp.py", "components/garbro": "GameRes.cs"}
            for module in submodules:
                (checkout / module).mkdir(parents=True)
                bundle.git_command(checkout, "update-index", "--add", "--cacheinfo", f"160000,{commit},{module}")
            bundle.git_command(
                checkout,
                "-c",
                "user.name=Toolkit Test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "Test optional submodule",
            )
            (checkout / "scripts/untracked-review.py").write_text("local output", encoding="utf-8")
            first = build_release.build(checkout, root / "one")
            for module, example in submodules.items():
                (checkout / module / example).write_text("external checkout", encoding="utf-8")
            second = build_release.build(checkout, root / "two")
            self.assertEqual(first["sha256"], second["sha256"])
            self.assertTrue(build_release.verify(first["archive"])["ok"])
            with zipfile.ZipFile(first["archive"]) as archive:
                prefix = bundle.load_bundle(ROOT)["name"] + "-" + bundle.load_bundle(ROOT)["version"] + "/"
                for module in submodules:
                    self.assertFalse(any(n.startswith(prefix + module + "/") for n in archive.namelist()))
                self.assertIn(prefix + "skills/ida-mcp-reverse/SKILL.md", archive.namelist())
                self.assertIn(prefix + ".gitmodules", archive.namelist())
                manifest = json.loads(archive.read(prefix + "SOURCE_MANIFEST.json"))
                self.assertEqual(manifest["gitlinks"], {name: commit for name in submodules})
                self.assertFalse({"garbro", "ida-mcp"} & {item["name"] for item in manifest["source_components"]})
                self.assertEqual(manifest["source_git"], bundle.source_git(checkout))
                self.assertNotIn(prefix + "scripts/untracked-review.py", archive.namelist())
                archive.extractall(root / "extracted")
            extracted = root / "extracted" / prefix.rstrip("/")
            repacked = build_release.build(extracted, root / "repacked")
            self.assertEqual(first["sha256"], repacked["sha256"])

            def edit_after_validation(*args, **kwargs):
                result = validate.validate(*args, **kwargs)
                (checkout / "README.md").write_text("concurrent edit")
                return result

            with patch.object(build_release, "validate", side_effect=edit_after_validation):
                with self.assertRaisesRegex(ValueError, "Git commit"):
                    build_release.build(checkout, root / "mixed")
            self.assertFalse((root / "mixed").exists())
            (checkout / "README.md").write_text("uncommitted edit", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "committed tracked"):
                build_release.build(checkout, root / "dirty")
            self.assertFalse((root / "dirty").exists())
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
