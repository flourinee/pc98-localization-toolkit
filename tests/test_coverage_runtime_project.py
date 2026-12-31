# SPDX-License-Identifier: GPL-2.0-only
"""Evidence graph integrity, deterministic writes and local project history."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch

from helpers import RuntimeCase, dump, fixture, make_op_report

from pc98_toolkit import ida, io
from pc98_toolkit import project_manifest as pm
from pc98_toolkit import project_vcs as vcs
from pc98_toolkit.errors import ManifestError


class Publication(RuntimeCase):
    def test_lock_protocol_and_nonoverwrite(self):
        path = self.root / "out"
        # Model the other platform's syscall interface without relying on host-specific modules.
        win = sys.platform != "win32"
        system = "win32" if win else "linux"
        service = Mock()
        module = "msvcrt" if win else "fcntl"
        with (
            patch.object(sys, "platform", system),
            patch.dict(sys.modules, {module: service}),
            patch("os.getuid", return_value=1000, create=True),
        ):
            with io._write_lock(path):
                pass
        operation = service.locking if win else service.flock
        operation.assert_called_once()
        io.atomic_write(path, b"a")
        with self.assertRaises(FileExistsError):
            io.atomic_write(path, b"b", overwrite=False)
        self.assertEqual(path.read_bytes(), b"a")

    def test_directory_shape_conflicts_links_and_rollback(self):
        stage, dest = self.root / "stage", (self.root / "dest").resolve()
        stage.mkdir()
        dest.mkdir()
        (stage / "a").mkdir()
        (stage / "a" / "file").touch()
        (dest / "a").touch()
        with self.assertRaises(FileExistsError):
            io.publish_directory(stage, dest)
        (dest / "a").unlink()
        (stage / "z").touch()
        (dest / "z").mkdir()
        with self.assertRaises(FileExistsError):
            io.publish_directory(stage, dest)
        (dest / "z").rmdir()
        (dest / "z").write_bytes(b"owned")
        with self.assertRaisesRegex(FileExistsError, "edited output"):
            io.publish_directory(stage, dest)
        resolve, replace = Path.resolve, Path.replace

        def redirected(path):
            return self.root if path == dest / "z" else resolve(path)

        with patch.object(Path, "resolve", redirected), self.assertRaisesRegex(ValueError, "linked"):
            io.publish_directory(stage, dest)

        def interrupted(path, target):
            if path == stage / "z":
                raise OSError("injected publish fault")
            return replace(path, target)

        with patch.object(Path, "replace", interrupted), self.assertRaisesRegex(OSError, "publish fault"):
            io.publish_directory(stage, dest, replace=True)
        self.assertEqual(list(dest.iterdir()), [dest / "z"])
        self.assertEqual((dest / "z").read_bytes(), b"owned")


class IDAProbe(RuntimeCase):
    def test_resolver_and_subprocess(self):
        here = Path(sys.executable)
        self.assertIsNone(ida.resolve_cli("", self.root))
        with patch("shutil.which", side_effect=[str(here), None]):
            self.assertEqual(ida.resolve_cli("custom", self.root), here.absolute())
            self.assertIsNone(ida.resolve_cli("other", self.root))
        self.assertEqual(ida._run(here, "-c", "print(' ok ')"), "ok")
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "not configured")):
            with self.assertRaisesRegex(ValueError, "not configured"):
                ida.check_hub(here)

    def test_discovery_identity_boundaries(self):
        cli = Path(sys.executable)
        image = self.root / "input"
        image.touch()
        instance = {"instance_id": "a"}
        metadata = {"input_file": str(image)}

        def check(config, instances, meta, **kwargs):
            sequence = ["idamcp-hub version", json.dumps(config), json.dumps(instances), json.dumps(meta)]
            with patch.object(ida, "_run", side_effect=sequence):
                return ida.check_hub(cli, **kwargs)

        with patch.object(ida, "_run", return_value="other tool"), self.assertRaisesRegex(ValueError, "upstream"):
            ida.check_hub(cli)
        with self.assertRaisesRegex(ValueError, "configuration"):
            check({"ida_python": 1}, [], {})
        with self.assertRaisesRegex(ValueError, "missing"):
            check({"ida_python": str(self.root / "bad")}, [], {})
        with self.assertRaisesRegex(ValueError, "identify"):
            check({}, [instance], {})
        with self.assertRaisesRegex(ValueError, "different input"):
            check({}, [instance], metadata, expected_input=cli)
        self.assertEqual(check({}, [instance], metadata)["status"], "connected")


class ProjectGraph(RuntimeCase):
    def setUp(self):
        super().setUp()
        self.manifest = self.root / "project.json"

    def test_invalid_selection_and_missing_requirements(self):
        options: dict[str, Any]
        for options in (
            {"name": ""},
            {"workflow": "missing"},
            {"dependencies": {}},
            {"dependencies": {"playtest": []}, "run_options": {"allow_runtime_checks": False}},
            {"run_options": {"enable_project_vcs": True}},
            {"dependencies": {"font_np2": [], "font_dosbox_x": []}, "run_options": {}},
        ):
            with self.assertRaises(ManifestError):
                values: dict[str, Any] = {"name": "project", **options}
                pm.create(**values)
        with self.assertRaisesRegex(ValueError, "invalid dependencies"):
            pm.validate_graph({"first": [], "second": ["first", "first"]})
        for key in ("build_music", "extract_cg", "build_hdi_image"):
            with self.assertRaisesRegex(ValueError, "baseline/release"):
                pm.create("custom", dependencies={"other": []}, run_options={key: True})
        image = pm.create(
            "image", "images", run_options={"extract_cg": True, "enable_project_vcs": False}, project_root=self.root
        )
        self.assertIn("cg_verify", pm.graph(image)["image_rebuild"])
        image["stages"]["baseline"]["evidence"] = ["a", "a"]
        with self.assertRaisesRegex(ValueError, "evidence"):
            pm.validate_shape(image)
        with self.assertRaisesRegex(ValueError, "migration"):
            pm.migrate(image, self.manifest)

    def test_completion_and_lineage(self):
        data = pm.create("glyphs", "font")
        folder = self.root / "sub"
        folder.mkdir()
        path = folder / "project"
        asset = self.root / "a"
        with self.assertRaisesRegex(ValueError, "exist"):
            pm.add_artifact(data, path, "missing", asset)
        asset.touch()
        pm.add_artifact(data, path, "src", asset)
        self.assertTrue(Path(data["artifacts"]["src"]["path"]).is_absolute())
        self.assertEqual(pm.evidence_roles(data, "font", ["src"]), {"src"})
        with self.assertRaisesRegex(ValueError, "source role"):
            pm.add_artifact(data, path, "bad", asset, ["unknown"])
        for name, evidence in (("absent", ["src"]), ("font", ["missing"]), ("font", [])):
            with self.assertRaises(ManifestError):
                pm.set_stage(data, path, name, "complete", evidence)
        other = self.root / "b"
        other.touch()
        pm.add_artifact(data, path, "target", other, ["src"])
        data["artifacts"]["target"]["source_hashes"] = {}
        asset.unlink()
        actual, problems = pm.current_hashes(data, path)
        self.assertIsNone(actual["src"])
        self.assertIn("target: source fingerprint set differs", problems)
        with self.assertRaisesRegex(ValueError, "stale"):
            pm.add_artifact(data, path, "derived", other, ["src"])
        for records in ([], ["unknown"]):
            data["stages"]["baseline"].update({"status": "complete", "evidence": records})
            self.assertIn("baseline", pm.verify(data, path)["stale_stages"])

    def test_consumer_registration_for_static_gate(self):
        data = pm.create("sample")
        text = fixture(self.root)
        report = make_op_report(self.root, text)
        pm.add_artifact(data, self.manifest, "text_manifest", self.root / "op-master.json")
        pm.add_artifact(data, self.manifest, "op_static_report", report)
        self.assertIn("register every rebuilt", str(pm.op_gate(data, self.manifest)))
        failed = io.read_json(report)
        failed["ok"] = False
        dump(report, failed)
        self.assertEqual(pm.op_gate(data, self.manifest)["status"], "failed")

    def test_cli_migration_and_changes(self):
        def invoke(command, *args, expected=0):
            return self.cli("project_manifest", command, "--manifest", self.manifest, *args, expected=expected)

        invoke("init", "--name", "proj")
        invoke("init", "--name", "proj", expected=2)
        invoke("add-artifact", "--role", "original_disk", "--path", dump(self.root / "src", {}))
        invoke("set-stage", "--stage", "baseline", "--status", "complete", "--evidence", "original_disk")
        self.assertTrue(json.loads(invoke("verify"))["ok"])
        legacy = dict(pm.create("old"), format=pm.LEGACY)
        dump(self.manifest, legacy)
        invoke("set-stage", "--stage", "baseline", "--status", "pending", expected=2)
        invoke("migrate", "--out", self.manifest, expected=2)
        invoke("migrate", "--out", self.root / "new")
        self.assertEqual(pm.load(self.root / "new")["format"], pm.FORMAT)


class SVNHistory(RuntimeCase):
    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.info = {"root": str(self.root), "repository_url": (self.root / "store").as_uri(), "revision": "12"}

    def test_info_and_disabled_history(self):
        with self.assertRaisesRegex(ValueError, "failed"):
            vcs.command([sys.executable, "-c", "raise SystemExit(3)"])
        xml = '<info><entry revision="2"><url>test</url><repository><root>file:///a</root></repository></entry></info>'
        completed = subprocess.CompletedProcess([], 0, xml)
        with patch.object(vcs, "command", return_value=completed):
            info = vcs.svn_info("svn", self.root)
            assert info is not None
            self.assertEqual(info["revision"], "2")
            completed.stdout = "<info/>"
            with self.assertRaisesRegex(ValueError, "working copy"):
                vcs.svn_info("svn", self.root)
            completed.returncode = 1
            self.assertIsNone(vcs.svn_info("svn", self.root))
        with self.assertRaisesRegex(ValueError, "backend"):
            vcs.ensure(self.root, True, "unknown")
        with self.assertRaisesRegex(ValueError, "directory"):
            vcs.ensure(dump(self.root / "file", {}), True)
        with patch("shutil.which", return_value=None):
            (self.root / ".svn").mkdir()
            with self.assertRaisesRegex(ValueError, "metadata"):
                vcs.ensure(self.root, True)
            (self.root / ".svn").rmdir()
            with self.assertRaisesRegex(ValueError, "unavailable"):
                vcs.checkpoint(self.root, ["file"], "test")
        with self.assertRaisesRegex(ValueError, "message"):
            vcs.checkpoint(self.root, [], "")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            vcs.checkpoint(self.root, ["file", "file"], "test")

    def test_repository_selection_and_creation(self):
        with (
            patch("shutil.which", side_effect=lambda name: name),
            patch.object(vcs, "command") as command,
            patch.object(vcs, "svn_info", return_value=self.info) as info,
        ):
            command.return_value = SimpleNamespace(returncode=0, stdout=str(self.root))
            with self.assertRaisesRegex(ValueError, "both Git"):
                vcs.ensure(self.root, True)
            command.return_value = SimpleNamespace(returncode=1)
            with self.assertRaisesRegex(ValueError, "conflicts"):
                vcs.ensure(self.root, True, "git")
            self.assertEqual(vcs.ensure(self.root, True)["backend"], "svn")
            info.return_value = None
            copy, repo = self.root / "wc", self.root / "store"
            with self.assertRaisesRegex(ValueError, "separate"):
                vcs.ensure(copy, True, "svn", copy)
            repo.mkdir()
            with self.assertRaisesRegex(ValueError, "does not belong"):
                vcs.ensure(copy, True, "svn", repo)
            repo.rmdir()
            for _ in range(2):
                self.assertEqual(vcs.ensure(copy, True, "svn", repo)["status"], "initialized")
            dump(copy / ".pc98-vcs.json", {})
            with self.assertRaisesRegex(ValueError, "marker"):
                vcs.ensure(copy, True, "svn", repo)

    def test_local_svn_checkpoint_includes_parents_and_deleted_paths(self):
        nested = self.root / "sub"
        nested.mkdir()
        (nested / "file").touch()
        with (
            patch.object(vcs, "ensure", return_value={"active": True, "backend": "svn"}),
            patch.object(vcs, "command") as run,
            patch.object(vcs, "svn_info") as info,
        ):
            info.return_value = dict(self.info, repository_url="https://example.invalid/")
            with self.assertRaisesRegex(ValueError, "local"):
                vcs.checkpoint(self.root, ["missing"], "test")
            info.side_effect = [self.info, None]
            with self.assertRaisesRegex(ValueError, "unknown missing"):
                vcs.checkpoint(self.root, ["missing"], "test")
            for status in ("added", "normal"):
                run.return_value = SimpleNamespace(stdout=f'<status><wc-status item="{status}"/></status>')
                info.side_effect = [self.info] * 3
                result = vcs.checkpoint(self.root, ["sub/file", "deleted"], "checkpoint")
                self.assertEqual(result["revision"], "12")
                self.assertEqual(nested in run.call_args.args[0], status == "added")
            self.assertIn("delete", [call.args[0][1] for call in run.call_args_list])
            info.side_effect = [self.info, None]
            with self.assertRaisesRegex(ValueError, "committed"):
                vcs.checkpoint(self.root, ["sub/file"], "test")

    def test_noop_git_checkpoint_preserves_revision(self):
        with (
            patch.object(vcs, "ensure", return_value={"active": True, "backend": "git"}),
            patch.object(vcs, "command", return_value=SimpleNamespace(returncode=0, stdout="same")) as run,
        ):
            report = vcs.checkpoint(self.root, ["file"], "no-op")
            self.assertEqual(report["revision"], "same")
            self.assertFalse(any("commit" in entry.args[0] for entry in run.call_args_list))

    def test_cli_vcs_disabled_by_configuration(self):
        project = self.root / "project"
        cfg = dump(
            self.root / "config",
            {
                "format": "pc98-skill-options-v1",
                "skill": "build-pc98-release",
                "options": {"enable_project_vcs": False},
            },
        )
        args = ["--project-root", project]
        self.cli("project_vcs", "init", *args)
        action = ["project_vcs", "checkpoint", *args, "--message", "test", "--path", "a"]
        self.assertIn("enable_project_vcs=false", self.cli(*action, "--config", cfg, expected=2))
        with patch("shutil.which", return_value=None):
            self.assertIn("unavailable", self.cli(*action, expected=2))
