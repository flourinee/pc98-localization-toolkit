# SPDX-License-Identifier: GPL-2.0-only
"""Failure and recovery cases for portable inventories and release tooling."""

import contextlib
import io
import json
import os
import subprocess
import sys
import sysconfig
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

from helpers import ROOT, cli, distribution_fixture, dump

sys.path.insert(0, str(ROOT / "scripts"))
import build_release
import bundle
import install
import validate


class PortableSources(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = distribution_fixture(self.tmp)
        self.target = self.tmp / "target"
        self.toolkit = self.source / "toolkit.json"
        self.data = bundle.read_json(self.toolkit)
        self.data.update(name="fixture", license="fixture")
        dump(self.toolkit, self.data)
        original_path = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), original_path))
        self.manifest = self.source / "SOURCE_MANIFEST.json"

    def source_inventory(self):
        data = dict(
            format="pc98-toolkit-source-v1",
            source_git={"revision": "c" * 40, "dirty": False},
            files=[
                dict(path=p.relative_to(self.source).as_posix(), bytes=p.stat().st_size, sha256=bundle.sha256(p))
                for p in bundle.source_files(self.source)
            ],
        )
        dump(self.manifest, data)
        return data

    def test_bundle_validation_requires_names_acyclic_dependencies_and_metadata(self):
        first = self.data["skills"][0]
        cases: list[dict[str, Any]] = [
            dict(format="v0"),
            dict(skills=[]),
            dict(skills=[first]),
            dict(skills=[dict(first, requires=["alpha"])]),
            dict(resources=[dict(name="alpha", required_by=[])]),
            dict(resources=[dict(name="lost", required_by=[])]),
            dict(version="mismatch"),
            dict(source_components=[dict(name="asset", path="wrong")]),
        ]
        for obj in cases:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                dump(self.toolkit, dict(self.data, **obj))
                bundle.load_bundle(self.source)
        item = dict(name="asset", path="components/asset", license="fixture")
        dump(self.toolkit, dict(self.data, source_components=[item]))
        dump(self.source / item["path"] / "UPSTREAM.json", dict(component=item["name"], license=item["license"]))
        with self.assertRaisesRegex(ValueError, "license"):
            bundle.load_bundle(self.source)
        (self.source / item["path"] / "LICENSE").write_text("fixture")
        bundle.load_bundle(self.source)
        with self.assertRaises(ValueError):
            bundle.selected_skills(self.data, ["missing"])
        (self.source / "skills/alpha/SKILL.md").unlink()
        with self.assertRaisesRegex(ValueError, "missing skill"):
            bundle.load_bundle(self.source)

    def test_inventory_checks_links_even_without_platform_symlink_privileges(self):
        comp = self.source / "components"
        file = dump(comp / "lib/info.json", {})
        (self.source / "skills/alpha/test.pyc").touch()
        (self.source / "other.txt").touch()
        self.assertIn(file, bundle.source_files(self.source))
        with self.assertRaisesRegex(ValueError, "unexpected"):
            bundle.listed_source_files(self.source, ["other.txt"])
        with self.assertRaisesRegex(ValueError, "invalid explicit"):
            bundle.source_files(self.source, source_manifest=dump(self.manifest, {}))
        self.manifest.unlink()
        for link, action in [
            (comp, "components"),
            (file.parent, "directory"),
            (file, "file links"),
            (self.toolkit, "archive"),
            (self.source / "skills/alpha/SKILL.md", "inventory"),
        ]:

            def linked(path, wanted=link):
                return path == wanted

            with (
                self.subTest(path=link),
                patch.object(Path, "is_symlink", linked),
                self.assertRaisesRegex(ValueError, "link"),
            ):
                if action == "inventory":
                    bundle.inventory(self.source / "skills")
                else:
                    bundle.source_files(self.source)
        with patch.object(Path, "is_symlink", return_value=True), self.assertRaisesRegex(ValueError, "links"):
            bundle.listed_source_files(self.source, ["toolkit.json"])
        (self.source / ".git").mkdir()
        with (
            patch.object(bundle, "git_command", return_value=subprocess.CompletedProcess([], 0, b"other")),
            self.assertRaisesRegex(ValueError, "actual Git checkout"),
        ):
            bundle.source_git(self.source)

    def test_target_and_receipt_validation(self):
        with patch.object(os, "environ", {**os.environ, "CODEX_HOME": str(self.tmp)}):
            self.assertEqual(install.target_path(), self.tmp / "skills")
        with patch.object(os, "environ", {}), patch.object(Path, "home", return_value=self.tmp):
            self.assertEqual(install.target_path(), self.tmp / ".codex/skills")
        with self.assertRaises(ValueError):
            install.target_path(self.tmp.anchor)
        for operation in [install.verify, install.uninstall]:
            with self.assertRaises(ValueError):
                operation(self.target)
        info = dict(format="pc98-toolkit-install-v2", target=str(self.target), installed={"alpha": {}})
        path = self.target / install.RECEIPT
        for bad in [{}, dict(info, installed={}), dict(info, resources=["invalid"])]:
            dump(path, bad)
            with self.assertRaises(ValueError):
                install.receipt_for(self.target)
        path.unlink()
        with self.assertRaises(ValueError):
            install.install(self.source, self.source / "skills")
        (self.target / "alpha").touch()
        with self.assertRaisesRegex(ValueError, "not a directory"):
            install.install(self.source, self.target, replace=True)

    def test_flat_installer_cli_and_missing_or_drifted_directories(self):
        script = ROOT / "scripts/install.py"
        cli(script, "install", "--source", self.source, "--target", self.target)
        cli(script, "verify", "--target", self.target)
        cli(script, "uninstall", "--target", self.target, "--dry-run")
        self.assertTrue(self.target.is_dir())
        (self.target / "alpha").rename(self.tmp / "moved")
        cli(script, "verify", "--target", self.target, expected=1)
        with self.assertRaisesRegex(ValueError, "installed skills changed"):
            install.install(self.source, self.target)
        cli(script, "uninstall", "--target", self.target, "--force")
        cli(script, "verify", "--target", self.target, expected=2)

    def test_failed_rollback_keeps_recoverable_files(self):
        original = Path.rename
        for action in ["install", "uninstall"]:
            target = self.target / action
            install.install(self.source, target)
            (self.source / "skills/alpha/revision").write_text(action)

            def interrupted(path, dest, op=action):
                if op == "uninstall" and (path.name == install.RECEIPT or "uninstalled" in path.parts):
                    raise OSError("injected restore failure")
                if op == "install" and "incoming" in Path(dest).parts:
                    raise OSError("injected rollback failure")
                return original(path, dest)

            with (
                self.subTest(action=action),
                patch.object(Path, "rename", interrupted),
                patch.object(install, "write_json", side_effect=OSError("receipt failure")),
                self.assertRaisesRegex(OSError, "rollback incomplete"),
            ):
                if action == "install":
                    install.install(self.source, target)
                else:
                    install.uninstall(target)
            self.assertTrue(any(self.target.glob(".pc98-install-*/*/alpha/SKILL.md")))

    def test_native_receipt_identity_rejects_stale_or_wrong_payload(self):
        from pc98_toolkit import native

        tool_dir = self.tmp / "package"
        manifest = dump(tool_dir / native.MANIFEST, {})
        for path in [tool_dir / "wrong.json", manifest]:
            with self.assertRaises(ValueError):
                install.native_payload(path, None)
        binary = tool_dir / native.FILENAME
        binary.write_bytes(b"test-stub-never-loaded")
        state = {"revision": "c" * 40, "dirty": False}
        metadata = dict(
            format="pc98-native-v1",
            api=native.API,
            filename=binary.name,
            platform=sysconfig.get_platform(),
            source_git=state,
            sha256=bundle.sha256(binary),
        )
        for invalid in [{}, dict(metadata, source_git={}), dict(metadata, sha256="incorrect")]:
            with self.assertRaises(ValueError):
                install.native_payload(dump(manifest, invalid), state)
        dump(manifest, metadata)
        with self.assertRaisesRegex(ValueError, "selection"):
            install.install(self.source, self.target, native_manifest=manifest)
        with (
            patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "bad ABI")),
            self.assertRaisesRegex(ValueError, "bad ABI"),
        ):
            install.probe_runtime(tool_dir)
        runtime = self.source / "skills/pc98-runtime/pc98_toolkit"
        runtime.mkdir(parents=True)
        (runtime / "native.py").touch()
        src = dict(self.data, skills=[*self.data["skills"], dict(name="game-compression-codecs", requires=[])])
        dump(self.toolkit, src)
        codec = self.source / "skills/game-compression-codecs"
        codec.mkdir()
        (codec / "SKILL.md").touch()
        self.source_inventory()
        with patch.object(install, "probe_runtime") as probe:
            install.install(self.source, self.target, native_manifest=manifest)
            self.assertTrue(install.verify(self.target)["ok"])
            self.assertEqual(probe.call_count, 2)
            (runtime / "unversioned.py").touch()
            with self.assertRaisesRegex(ValueError, "untracked"):
                install.install(self.source, self.target, native_manifest=manifest)
            (runtime / "unexpected.pyd").touch()
            with self.assertRaisesRegex(ValueError, "binaries"):
                install.install(self.source, self.target, native_manifest=manifest)
        dump(self.toolkit, self.data)
        receipt = install.receipt_for(self.target)
        receipt["installed"].pop("game-compression-codecs")
        dump(self.target / install.RECEIPT, receipt)
        with self.assertRaisesRegex(ValueError, "resources"):
            install.install(self.source, self.target)

    def test_build_paths_and_external_checksums(self):
        report = self.source_inventory()
        with (
            patch.object(build_release, "validate", return_value={"ok": False, "problems": ["bad fixture"]}),
            self.assertRaisesRegex(ValueError, "bad fixture"),
        ):
            build_release.build(self.source, self.target)
        with patch.object(build_release, "validate", return_value={"ok": True}):
            with (
                patch.object(build_release, "read_json", return_value={"files": []}),
                self.assertRaisesRegex(ValueError, "differ"),
            ):
                build_release.build(self.source, self.target)
            with self.assertRaisesRegex(ValueError, "outside"):
                build_release.build(self.source, self.source / "skills/out")
            result = build_release.build(self.source, self.target)
            with self.assertRaises(FileExistsError):
                build_release.build(self.source, self.target)
            self.assertEqual(result["files"], len(report["files"]) + 1)
        script = ROOT / "scripts/build_release.py"
        cli(script, "--verify", result["archive"])
        cli(script, "--verify-dir", self.target)
        sums = self.target / "SHA256SUMS"
        for text in ["0  ../source.zip", "0  missing.zip", "0  " + Path(result["archive"]).name]:
            sums.write_text(text)
            cli(script, "--verify-dir", self.target, expected=2)

    def test_archive_readback_rejects_metadata_and_inventory_mismatches(self):
        self.source_inventory()
        manifest = bundle.read_json(self.manifest)
        archive = self.tmp / "fixture.zip"
        info = dict(path="toolkit.json", bytes=self.toolkit.stat().st_size, sha256=bundle.sha256(self.toolkit))

        def make_zip(files):
            with zipfile.ZipFile(archive, "w") as z:
                for name, payload in files.items():
                    entry = zipfile.ZipInfo(name)
                    entry.external_attr = (0o040755 if name.endswith("/") else 0o100644) << 16
                    z.writestr(entry, payload)

        for values in [{}, {"../path": "x"}, {"x/dir/": ""}, {"x/a": "", "y/a": ""}]:
            make_zip(values)
            with self.assertRaises(ValueError):
                build_release.verify(archive)
        for bad in [
            {},
            dict(manifest, files=[info, info]),
            manifest,
            dict(manifest, files=[info], version="other", name="demo"),
        ]:
            make_zip({"x/SOURCE_MANIFEST.json": json.dumps(bad), "x/toolkit.json": self.toolkit.read_bytes()})
            with self.assertRaises(ValueError):
                build_release.verify(archive)

    def test_validation_reports_bad_public_data_in_one_pass(self):
        root = self.source
        for name in ("requirements.in", "skills/pc98-runtime/pc98_toolkit/font-requirements.in", "LICENSE"):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("Pillow==example\n" if name == "requirements.in" else "")
        (root / "skills/alpha/SKILL.md").write_text("invalid header")
        (root / "skills/beta/SKILL.md").write_text("---\nname: other\n---\n[TODO: marker]")
        (root / "skills/extra").mkdir()
        entry = {"path": "VERSION", "sha256": "wrong", "bytes": 0}
        dump(root / "third_party.json", dict(components=[], license_copies=[entry, dict(entry, path="../missing")]))
        folder = root / "examples"
        folder.mkdir()
        (folder / "bad.py").write_text("invalid python)")
        (folder / "bad.json").write_text("{")
        (folder / "bad.yaml").write_text("[")
        (folder / "bad.exe").touch()
        (folder / "link.md").write_bytes(b"[missing](absent)\r\n")
        (folder / "private.txt").write_text("/" + "home" + "/x/path\n" + "ghp_" + "k" * 30)
        data = self.data
        data["skills"] = [dict(item, kind="shared") for item in data["skills"]]
        dump(self.toolkit, data)
        sys_path = list(sys.path)
        try:
            errors = "\n".join(validate.validate(root)["problems"])
        finally:
            sys.path[:] = sys_path
        for reason in [
            "root file",
            "expected ten",
            "four shared",
            "directory differs",
            "font packaging",
            "run-option",
            "frontmatter",
            "name/description",
            "unfinished",
            "UI metadata",
            "third-party source",
            "license",
            "excluded artifact",
            "LF",
            "absolute path",
            "credential-shaped",
            "Python syntax",
            "invalid JSON",
            "invalid YAML",
            "missing/nonportable",
        ]:
            self.assertIn(reason, errors)
        report = self.tmp / "status.json"
        with (
            patch.object(sys, "argv", ["validate", "--root", str(root), "--report", str(report)]),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(validate.main(), 1)
        self.assertFalse(bundle.read_json(report)["ok"])
        cli(ROOT / "scripts/validate.py", "--root", self.target, expected=2)

    def test_validate_bound_options_and_git_footprint(self):
        from pc98_toolkit.options import project_catalog

        root = self.source
        (root / "LICENSE").touch()
        (root / "requirements.in").touch()
        (root / "skills/pc98-runtime/pc98_toolkit").mkdir(parents=True)
        (root / "skills/pc98-runtime/pc98_toolkit/font-requirements.in").touch()
        dump(root / "third_party.json", dict(components=[], license_copies=[]))
        catalogs: list[dict[str, Any]] = []
        shared = next(iter(project_catalog()))
        catalogs.append(dict(options={shared: dict(default="bad-default")}))
        catalogs.append(dict(options={"extra": dict(default=True)}))
        for name, spec in [
            ("missing.py", {}),
            ("known.py", {"arguments": {"--x": "missing"}}),
            ("known.py", {"context": {"--y": "missing"}}),
        ]:
            catalogs.append(dict(options={}, tools={name: spec}))
        catalogs.append(dict(options={}, tools={}, shared={"unknown": []}))
        skills = []
        for n, catalog in enumerate(catalogs):
            name = f"skill{n}"
            folder = root / "skills" / name
            skills.append(dict(kind="pc98", name=name, requires=[]))
            dump(folder / "config/options.json", catalog)
            dump(folder / "config/defaults.json", dict(options={}, context={}))
            dump(folder / "agents/openai.yaml", {"interface": {}})
            (folder / "SKILL.md").write_text("---\nname: " + name + "\ndescription: Demo\n---\n")
            (folder / "scripts").mkdir()
            (folder / "scripts/known.py").touch()
        dump(self.toolkit, dict(self.data, skills=skills))
        (root / ".git").mkdir()
        names = b"extra.txt\x00scripts/bad.dll\x00scripts/.artifacts/a.py\x00"
        with (
            patch("pc98_options.resolve_one"),
            patch.object(validate, "source_files", return_value=[]),
            patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, names)),
        ):
            errors = "\n".join(validate.validate(root)["problems"])
        for reason in [
            "default differs",
            "defaults disagree",
            "missing configured",
            "bound option",
            "bound context",
            "handoff",
            "default prompt",
            "short description",
            "unexpected tracked",
            "excluded artifact is tracked",
            "local artifact is tracked",
        ]:
            self.assertIn(reason, errors)
