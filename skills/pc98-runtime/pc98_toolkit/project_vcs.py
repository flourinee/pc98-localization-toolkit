#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Initialize local Git/SVN project history and checkpoint explicit files without backups."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from .options import configured_args, PROJECT_VCS_STATE


def record_state(result):
    root = Path(result["project_root"])
    marker = root / PROJECT_VCS_STATE
    if not root.is_dir() or (not result["enabled"] and not marker.exists()):
        return result
    if marker.exists() and json.loads(marker.read_text(encoding="utf-8")).get("format") != "pc98-project-vcs-v1":
        raise ValueError("project VCS marker already exists with an unknown format")
    state = {"format": "pc98-project-vcs-v1", "enabled": result["enabled"], "active": result["active"],
             "backend": result.get("backend"), "backup_policy": result["backup_policy"]}
    payload = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if marker.exists() and marker.read_bytes() == payload:
        return result
    temporary = marker.with_name(marker.name + ".tmp")
    with temporary.open("xb") as handle:
        handle.write(payload)
    try:
        temporary.replace(marker)
    finally:
        temporary.unlink(missing_ok=True)
    return result


def command(args, *, cwd=None, check=True):
    env = dict(os.environ)
    if Path(str(args[0])).stem.lower() == 'git':
        for key in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_COMMON_DIR','GIT_OBJECT_DIRECTORY','GIT_ALTERNATE_OBJECT_DIRECTORIES','GIT_NAMESPACE',
                    'GIT_LITERAL_PATHSPECS','GIT_GLOB_PATHSPECS','GIT_NOGLOB_PATHSPECS','GIT_ICASE_PATHSPECS'):
            env.pop(key, None)
    result = subprocess.run([str(item) for item in args], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8")
    if check and result.returncode:
        raise ValueError(f"{Path(str(args[0])).name} failed: " + (result.stderr.strip() or result.stdout.strip()))
    return result


def svn_info(executable, path):
    result = command([executable, "info", "--xml", "--non-interactive", "--", path], check=False)
    if result.returncode:
        return None
    entry = ET.fromstring(result.stdout).find("entry")
    if entry is None:
        raise ValueError("svn info did not identify a working copy")
    return {"root": entry.findtext("wc-info/wcroot-abspath"), "url": entry.findtext("url"),
            "repository_url": entry.findtext("repository/root"), "revision": entry.get("revision")}


def ensure(project_root, enabled=False, backend="auto", svn_repository=None):
    if type(enabled) is not bool:
        raise ValueError("project VCS enable switch must be boolean")
    if backend not in ("auto", "git", "svn"):
        raise ValueError("project VCS backend must be auto, git or svn")
    root = Path(project_root).resolve()
    result = {"enabled": bool(enabled), "active": False, "project_root": str(root),
              "backup_policy": "vcs-only" if enabled else "project-policy"}
    if not enabled:
        return record_state({**result, "status": "disabled"})
    git, svn, svnadmin = (shutil.which(name) for name in ("git", "svn", "svnadmin"))
    if root.exists() and not root.is_dir():
        raise ValueError("project root must be a directory")
    git_root, svn_state = None, None
    probe_root = next((path for path in (root, *root.parents) if path.is_dir()), root)
    if git:
        probe = command([git, "-C", probe_root, "rev-parse", "--show-toplevel"], check=False)
        if probe.returncode == 0:
            candidate = Path(probe.stdout.strip()).resolve()
            ignored = command([git, "-C", candidate, "check-ignore", "--quiet", "--", root.as_posix() + "/"], check=False)
            if candidate == root or ignored.returncode != 0:
                git_root = candidate
    if root.is_dir():
        if svn:
            svn_state = svn_info(svn, root)
    if git_root and svn_state:
        raise ValueError("project belongs to both Git and SVN; reconcile before automatic version management")
    existing = "git" if git_root else "svn" if svn_state else None
    if existing and backend not in ("auto", existing):
        raise ValueError("selected VCS conflicts with the existing repository")
    if git_root is not None:
        root.mkdir(parents=True, exist_ok=True)
        return record_state({**result, "active": True, "status": "reused", "backend": "git",
                             "repository_root": str(git_root), "local_repository": True})
    if svn_state is not None:
        root.mkdir(parents=True, exist_ok=True)
        return record_state({**result, "active": True, "status": "reused", "backend": existing,
                "repository_root": str(Path(svn_state["root"]).resolve()),
                "local_repository": urlsplit(svn_state["repository_url"]).scheme == "file"})
    if (root / ".git").exists() or (root / ".svn").exists():
        raise ValueError("existing repository metadata could not be read; do not create a nested/replacement repository")
    selected = backend if backend != "auto" else "git" if git else "svn" if svn and svnadmin else None
    if selected is None or (selected == "git" and not git) or (selected == "svn" and not (svn and svnadmin)):
        return record_state({**result, "status": "unavailable", "requested_backend": backend,
                "reason": "Git or both svn and svnadmin are required; no repository or backup was created"})
    if selected == "git":
        root.mkdir(parents=True, exist_ok=True)
        command([git, "init", "--", root])
        repository = root
    else:
        repository = Path(svn_repository).resolve() if svn_repository else root.with_name(root.name + ".svn-repository")
        if repository == root or repository.is_relative_to(root) or root.is_relative_to(repository):
            raise ValueError("SVN repository and working copy must be separate sibling/independent locations")
        marker = repository / "pc98-project.json"
        if repository.exists():
            if not marker.is_file() or json.loads(marker.read_text(encoding="utf-8")).get("project_root") != str(root):
                raise ValueError("SVN repository path already exists and does not belong to this project")
        else:
            repository.parent.mkdir(parents=True, exist_ok=True)
            command([svnadmin, "create", repository])
            marker.write_text(json.dumps({"project_root": str(root)}, ensure_ascii=False) + "\n", encoding="utf-8")
        root.mkdir(parents=True, exist_ok=True)
        command([svn, "checkout", "--depth", "empty", "--ignore-externals", "--non-interactive", repository.as_uri(), root])
    return record_state({**result, "active": True, "status": "initialized", "backend": selected, "repository_root": str(root),
            "repository_store": str(repository), "local_repository": True, "checkpoint_required": True})


def checkpoint(project_root, paths, message, backend="auto"):
    root = Path(project_root).resolve()
    if not isinstance(message, str) or not message.strip() or not paths:
        raise ValueError("checkpoint requires a message and explicit project files")
    selected = []
    for value in paths:
        path = (root / value).resolve()
        if not path.is_relative_to(root) or path == root or path.is_dir() or any(part in (".git", ".svn") for part in path.relative_to(root).parts):
            raise ValueError("checkpoint paths must be explicit files inside the project, not repository metadata")
        selected.append(path)
    if len(selected) != len(set(selected)):
        raise ValueError("duplicate checkpoint file")
    state = ensure(root, True, backend)
    if not state["active"]:
        raise ValueError("project version control is unavailable; cannot checkpoint updates")
    marker = root / PROJECT_VCS_STATE
    if marker.is_file() and marker not in selected:
        selected.append(marker)
    if state["backend"] == "git":
        git = shutil.which("git")
        relative = [path.relative_to(root).as_posix() for path in selected]
        prefix = [git, "--literal-pathspecs", "-C", root]
        command([*prefix, "add", "--", *relative])
        changed = command([*prefix, "diff", "--cached", "--quiet", "--", *relative], check=False)
        if changed.returncode not in (0, 1):
            raise ValueError("could not inspect the staged project checkpoint")
        if changed.returncode:
            command([*prefix, "commit", "--only", "-m", message, "--", *relative])
        revision = command([git, "-C", root, "rev-parse", "HEAD"]).stdout.strip()
    else:
        svn = shutil.which("svn")
        info = svn_info(svn, root)
        if not info or urlsplit(info["repository_url"]).scheme != "file":
            raise ValueError("automatic SVN checkpoints require a local file:// repository; remote commits need a separate explicit workflow")
        targets = set(selected)
        for path in selected:
            if path.exists():
                command([svn, "add", "--parents", "--force", "--depth", "empty", "--", path])
            elif svn_info(svn, path):
                command([svn, "delete", "--force", "--", path])
            else:
                raise ValueError("cannot checkpoint an unknown missing SVN file")
            for parent in path.parents:
                if parent == root:
                    break
                status = command([svn, "status", "--xml", "--depth", "empty", "--", parent]).stdout
                if any(node.get("item") == "added" for node in ET.fromstring(status).iter("wc-status")):
                    targets.add(parent)
        command([svn, "commit", "--depth", "empty", "--non-interactive", "-m", message, "--", *sorted(targets)])
        revision = svn_info(svn, info["repository_url"])["revision"]
    return {"ok": True, "backend": state["backend"], "revision": str(revision), "files": [str(path) for path in selected], "backup_created": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "checkpoint"):
        child = sub.add_parser(name)
        child.add_argument("--project-root", type=Path, required=True)
        child.add_argument("--backend", choices=["auto", "git", "svn"], default="auto")
        if name == "init":
            child.add_argument("--enabled", action=argparse.BooleanOptionalAction, default=False)
            child.add_argument("--svn-repository", type=Path)
        else:
            child.add_argument("--path", action="append", required=True)
            child.add_argument("--message", required=True)
    args = configured_args(parser, "build-pc98-release", "project_vcs.py")
    try:
        if args.command == "init":
            result = ensure(args.project_root, args.enabled, args.backend, args.svn_repository)
        else:
            if args.pc98_options and not args.pc98_options.get("enable_project_vcs"):
                raise ValueError("enable_project_vcs=false")
            result = checkpoint(args.project_root, args.path, args.message, args.backend)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("status") != "unavailable" else 1
    except (OSError, ValueError, ET.ParseError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
