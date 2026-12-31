# SPDX-License-Identifier: GPL-2.0-only
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import SKILLS, cli, dump, options

sys.path.insert(0, str(SKILLS / "build-pc98-release/scripts"))
import project_vcs as vcs

import helpers as suite


class GitRequirementTests(unittest.TestCase):
    def test_missing_git_fails_integration_setup_instead_of_skipping(self):
        case = ProjectVcsTests("test_git_init_is_idempotent_and_checkpoints_preserve_only_selected_files")
        result = unittest.TestResult()
        with patch.object(shutil, "which", return_value=None):
            case.run(result)
        self.assertFalse(result.skipped)
        self.assertEqual(len(result.errors), 1)
        self.assertIn("Git is required", result.errors[0][1])


class ProjectVcsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-project-vcs-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project = self.root / "game project"
        git = shutil.which("git")
        if not git:
            raise RuntimeError("Git is required by the project VCS integration tests")
        self.git = git

    def git_command(self, *args, project=None):
        return vcs.command([self.git, "-C", project or self.project, *args]).stdout.strip()

    def identity(self, project=None):
        self.git_command("config", "user.name", "PC98 synthetic test", project=project)
        self.git_command("config", "user.email", "synthetic@example.invalid", project=project)
        self.git_command("config", "commit.gpgsign", "false", project=project)

    def test_disabled_and_missing_environment_do_not_create_repositories(self):
        self.assertEqual(vcs.ensure(self.project, False)["status"], "disabled")
        self.assertFalse(self.project.exists())
        with patch.object(shutil, "which", return_value=None):
            result = vcs.ensure(self.project, True)
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(result["active"])
        self.assertFalse(self.project.exists())

    def test_git_init_is_idempotent_and_checkpoints_preserve_only_selected_files(self):
        first = vcs.ensure(self.project, True)
        self.assertEqual(first["backend"], "git")
        self.assertTrue((self.project / ".git").is_dir())
        self.identity()
        selected = self.project / "text.json"
        selected.write_text("old text", encoding="utf-8")
        other = self.project / "unrelated.txt"
        other.write_text("user staged change", encoding="utf-8")
        self.git_command("add", "--", other.name)
        initial = vcs.checkpoint(self.project, [selected.name], "Synthetic baseline")
        self.assertEqual(self.git_command("show", initial["revision"] + ":text.json"), "old text")
        self.assertIn("unrelated.txt", self.git_command("diff", "--cached", "--name-only"))
        selected.write_text("new text", encoding="utf-8")
        updated = vcs.checkpoint(self.project, [selected.name], "Synthetic update")
        self.assertNotEqual(initial["revision"], updated["revision"])
        self.assertEqual(self.git_command("show", initial["revision"] + ":text.json"), "old text")
        self.assertEqual(vcs.ensure(self.project, True)["status"], "reused")
        self.assertFalse(list(self.project.rglob("*.bak")))

    def test_git_ancestor_is_reused_but_an_ignored_project_gets_its_own_repository(self):
        vcs.ensure(self.project, True)
        child = self.project / "child"
        result = vcs.ensure(child, True)
        self.assertEqual(Path(result["repository_root"]), self.project)
        self.assertFalse((child / ".git").exists())
        self.assertTrue((child / options.PROJECT_VCS_STATE).exists())
        (self.project / ".gitignore").write_text("ignored/\n", encoding="utf-8")
        ignored = self.project / "ignored"
        result = vcs.ensure(ignored, True)
        self.assertEqual(result["status"], "initialized")
        self.assertTrue((ignored / ".git").is_dir())

    def test_checkpoint_treats_filenames_as_literal_paths(self):
        vcs.ensure(self.project, True)
        self.identity()
        selected = self.project / "text[1].json"
        selected.write_text("selected", encoding="utf-8")
        (self.project / "text1.json").write_text("unrelated", encoding="utf-8")
        self.git_command("add", "--", "text1.json")
        # Restoring os.environ in place drops inherited empty Git values on Windows.
        with patch.object(os, "environ", dict(os.environ, GIT_GLOB_PATHSPECS="1")):
            result = vcs.checkpoint(self.project, [selected.name], "Synthetic literal path")
        committed = self.git_command("ls-tree", "--name-only", result["revision"]).splitlines()
        self.assertIn("text[1].json", committed)
        self.assertNotIn("text1.json", committed)
        self.assertIn("text1.json", self.git_command("diff", "--cached", "--name-only"))

    def test_project_marker_suppresses_legacy_atomic_backups(self):
        vcs.ensure(self.project, True)
        target = dump(self.project / "master.json", {"version": 1})
        before = suite.tm.digest(target.read_bytes())
        suite.tm.atomic_json(target, {"version": 2}, expected=before, backup=True)
        self.assertEqual(json.loads(target.read_text())["version"], 2)
        self.assertFalse(target.with_name("master.json.bak").exists())

    def test_configured_project_init_creates_repository_and_records_state(self):
        config = dump(
            self.root / "options.json",
            {
                "format": options.CONFIG_FORMAT,
                "skill": "build-pc98-release",
                "options": {"enable_project_vcs": True, "project_vcs_backend": "git"},
                "context": {},
            },
        )
        manifest = self.project / "work/project.json"
        cli(
            SKILLS / "build-pc98-release/scripts/project_manifest.py",
            "init",
            "--manifest",
            manifest,
            "--name",
            "Synthetic",
            "--project-root",
            self.project,
            "--config",
            config,
        )
        data = json.loads(manifest.read_text())
        self.assertTrue(data["project"]["version_control"]["active"])
        self.assertEqual(data["project"]["version_control"]["backup_policy"], "vcs-only")
        self.assertTrue((self.project / ".git").is_dir())

    def test_conflicting_backend_and_outside_checkpoint_paths_fail(self):
        vcs.ensure(self.project, True)
        with self.assertRaisesRegex(ValueError, "conflicts"):
            vcs.ensure(self.project, True, "svn")
        with self.assertRaisesRegex(ValueError, "inside the project"):
            vcs.checkpoint(self.project, ["../outside.txt"], "Invalid path")

    def test_git_environment_cannot_redirect_project_updates_to_another_repository(self):
        other = self.root / "other"
        vcs.ensure(other, True)
        env = dict(os.environ, GIT_DIR=str(other / ".git"), GIT_WORK_TREE=str(other))
        with patch.object(os, "environ", env):
            state = vcs.ensure(self.project, True, "git")
        self.assertEqual(Path(state["repository_root"]), self.project)
        self.assertTrue((self.project / ".git").is_dir())

    def test_svn_initialization_and_history_when_the_backend_is_available(self):
        svn = shutil.which("svn")
        if not (svn and shutil.which("svnadmin")):
            self.assertEqual(vcs.ensure(self.project, True, "svn")["status"], "unavailable")
            self.assertFalse(self.project.exists())
            return
        state = vcs.ensure(self.project, True, "svn")
        target = self.project / "nested/text.txt"
        target.parent.mkdir()
        target.write_text("before", encoding="utf-8")
        first = vcs.checkpoint(self.project, ["nested/text.txt"], "Synthetic baseline", "svn")
        target.write_text("after", encoding="utf-8")
        second = vcs.checkpoint(self.project, ["nested/text.txt"], "Synthetic update", "svn")
        content = vcs.command(
            [svn, "cat", "-r", first["revision"], Path(state["repository_store"]).as_uri() + "/nested/text.txt"]
        ).stdout
        self.assertEqual(content, "before")
        target.unlink()
        third = vcs.checkpoint(self.project, ["nested/text.txt"], "Synthetic removal", "svn")
        self.assertGreater(int(third["revision"]), int(second["revision"]))
        self.assertTrue((self.project / ".svn").is_dir())
        self.assertFalse(list(self.project.rglob("*.bak")))


if __name__ == "__main__":
    unittest.main()
