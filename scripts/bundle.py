# SPDX-License-Identifier: GPL-2.0-only
"""Small source-bundle primitives shared by local installation and release tools."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, TypedDict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/pc98-runtime"))
from pc98_toolkit.io import atomic_json, sha256_file  # noqa: E402
from pc98_toolkit.io import read_json as read_json

sha256 = sha256_file
write_json = atomic_json


class SourceGit(TypedDict):
    revision: str
    dirty: bool


NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ROOT_FILES = {
    ".gitignore",
    ".gitattributes",
    ".gitmodules",
    "AGENTS.md",
    "VERSION",
    "LICENSE",
    "NOTICE.md",
    "THIRD_PARTY_NOTICES.md",
    "README.md",
    "README.en.md",
    "CHANGELOG.md",
    "requirements.txt",
    "requirements-dev.txt",
    "config.example.json",
    "toolkit.json",
    "third_party.json",
    "run-options.example.json",
    "pyproject.toml",
    "requirements.in",
    "requirements-dev.in",
    "requirements.lock",
    "requirements-dev.lock",
}
SOURCE_DIRS = {".github", "skills", "scripts", "tests", "examples", "docs", "LICENSES", "components"}
# A populated external checkout stays outside toolkit releases, including non-Git inventories.
EXTERNAL_COMPONENTS = {"ida-mcp", "garbro"}
COMPONENT_TRANSIENT_DIRS = {
    ".git",
    ".artifacts",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
}
COMPONENT_ARTIFACT_SUFFIXES = {
    ".exe",
    ".dll",
    ".idb",
    ".i64",
    ".id0",
    ".id1",
    ".id2",
    ".nam",
    ".til",
    ".zip",
    ".pyc",
    ".pyo",
    ".pyd",
    ".so",
    ".o",
    ".a",
    ".obj",
}


def component_source_files(directory: Path) -> Iterator[Path]:
    for parent, directories, names in os.walk(directory):
        if Path(parent) == directory:
            directories[:] = [name for name in directories if name.casefold() not in EXTERNAL_COMPONENTS]
        for name in directories:
            if (Path(parent) / name).is_symlink():
                raise ValueError("component source cannot follow directory links")
        directories[:] = sorted(
            name
            for name in directories
            if name not in COMPONENT_TRANSIENT_DIRS and not name.startswith(".venv") and not name.endswith(".egg-info")
        )
        for name in sorted(names):
            path = Path(parent) / name
            if path.is_symlink():
                raise ValueError("component source cannot follow file links")
            if (
                path.suffix.lower() not in COMPONENT_ARTIFACT_SUFFIXES
                and name not in {".env", "config.local.json"}
                and not name.startswith(".env.")
            ):
                yield path


DEPLOY_EXCLUDES = ("tests", "test_*.py", "op_test_fixture.py", "requirements-test.txt")


def inventory(folder: Path, *, deployment_source: bool = False) -> dict[str, str]:
    result = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"symbolic links are not source/installation files: {path}")
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if deployment_source and any(
            fnmatch.fnmatch(part, pattern) for part in path.relative_to(folder).parts for pattern in DEPLOY_EXCLUDES
        ):
            continue
        if path.is_file():
            result[path.relative_to(folder).as_posix()] = sha256(path)
    return result


def git_command(root: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(["git", "-C", str(root), *args], env=env, capture_output=True, check=True)


def source_git(root: Path) -> SourceGit | None:
    root = Path(root).resolve()
    if not (root / ".git").exists():
        return None
    top = git_command(root, "rev-parse", "--show-toplevel").stdout.decode("utf-8").strip()
    if Path(top).resolve() != root:
        raise ValueError("source must be the actual Git checkout root")
    return {
        "revision": git_command(root, "rev-parse", "--verify", "HEAD").stdout.decode("ascii").strip(),
        "dirty": bool(git_command(root, "status", "--porcelain", "--untracked-files=no").stdout),
    }


def listed_source_files(root: Path, names: Iterable[str]) -> list[Path]:
    resolved_root = root.resolve()
    result, seen = [], set()
    for name in names:
        if not name or "\\" in name or ":" in name:
            raise ValueError("unsafe source inventory path")
        parts = name.split("/")
        if any(part in ("", ".", "..") for part in parts) or name in seen:
            raise ValueError("unsafe/duplicate source inventory path: " + name)
        if len(parts) > 1 and parts[0] == "components" and parts[1].casefold() in EXTERNAL_COMPONENTS:
            raise ValueError("external submodule cannot be bundled: " + name)
        seen.add(name)
        if parts[0] not in SOURCE_DIRS and name not in ROOT_FILES:
            raise ValueError("unexpected source inventory path: " + name)
        path = root.joinpath(*parts)
        if not path.resolve().is_relative_to(resolved_root) or any(
            p.is_symlink() for p in (path, *path.parents) if p != root
        ):
            raise ValueError("source inventory cannot follow links: " + name)
        if not path.is_file():
            raise ValueError("missing source inventory file: " + name)
        result.append(path)
    return sorted(result)


def source_files(
    root: Path, *, source_manifest: str | Path | None = None, require_manifest: bool = False
) -> list[Path]:
    root = Path(root)
    if (root / ".git").exists():
        # Gitlinks (160000) name commits, not files, even after submodule initialization.
        records = git_command(root, "ls-files", "--stage", "-z").stdout.split(b"\0")
        names = (
            record.split(b"\t", 1)[1].decode("utf-8")
            for record in records
            if record and not record.startswith(b"160000 ")
        )
        return listed_source_files(root, names)
    manifest = Path(source_manifest) if source_manifest else root / "SOURCE_MANIFEST.json"
    if manifest.is_file():
        data = read_json(manifest)
        if data.get("format") != "pc98-toolkit-source-v1" or not data.get("files"):
            raise ValueError("invalid explicit source manifest")
        files = listed_source_files(root, [entry["path"] for entry in data["files"]])
        for entry in data["files"]:
            path = root / entry["path"]
            if sha256(path) != entry["sha256"] or path.stat().st_size != entry["bytes"]:
                raise ValueError("source manifest hash/size mismatch: " + entry["path"])
        return files
    if require_manifest:
        raise ValueError(
            "source release requires a Git checkout or an explicit SOURCE_MANIFEST.json (--source-manifest)"
        )
    result = []
    for child in sorted(root.iterdir()):
        if child.name == "components":
            if child.is_symlink():
                raise ValueError("source components cannot be a symbolic link")
            candidates = list(component_source_files(child))
        elif child.name in SOURCE_DIRS:
            candidates = [child, *sorted(child.rglob("*"))]
        elif child.name in ROOT_FILES:
            candidates = [child]
        else:
            continue
        for path in candidates:
            relative = path.relative_to(root)
            if "__pycache__" in relative.parts or path.suffix == ".pyc":
                continue
            if path.is_symlink():
                raise ValueError(f"source archive cannot follow a link: {relative}")
            if path.is_file():
                result.append(path)
    return sorted(result)


def native_revision(root: Path) -> SourceGit | None:
    """A binary can be installed only against identifiable, matching source."""
    state = source_git(root)
    if state is None and (root / "SOURCE_MANIFEST.json").is_file():
        source_files(root, require_manifest=True)
        state = read_json(root / "SOURCE_MANIFEST.json").get("source_git")
    return state


def load_bundle(root: Path) -> dict[str, Any]:
    data = read_json(root / "toolkit.json")
    if not isinstance(data, dict) or data.get("format") != "pc98-skill-bundle-v1":
        raise ValueError("unsupported bundle manifest")
    entries = data.get("skills", [])
    names = [item["name"] for item in entries]
    if len(set(names)) != len(names) or not names or any(not NAME.fullmatch(n) for n in names):
        raise ValueError("invalid or duplicate skill names")
    graph = {item["name"]: item["requires"] for item in entries}
    visiting, done = set(), set()

    def visit(name):
        if name not in graph:
            raise ValueError(f"unknown dependency: {name}")
        if name in visiting:
            raise ValueError(f"dependency cycle: {name}")
        if name in done:
            return
        visiting.add(name)
        for dependency in graph[name]:
            visit(dependency)
        visiting.remove(name)
        done.add(name)

    for name in graph:
        visit(name)
        if not (root / "skills" / name / "SKILL.md").is_file():
            raise ValueError(f"missing skill: {name}")
    resources = data.get("resources", [])
    for item in resources:
        name = item["name"]
        if not NAME.fullmatch(name) or name in graph or not set(item["required_by"]) <= set(graph):
            raise ValueError("invalid resource/dependency")
        directory = root / "skills" / name
        if not directory.is_dir() or (directory / "SKILL.md").exists():
            raise ValueError("resources must exist without an extra skill entrypoint")
    for item in data.get("source_components", []):
        if not NAME.fullmatch(item["name"]) or item.get("path") != "components/" + item["name"]:
            raise ValueError("invalid source component path")
        directory = root / item["path"]
        provenance = read_json(directory / "UPSTREAM.json")
        if (
            provenance.get("component") != item["name"]
            or provenance.get("license") != item.get("license")
            or not (directory / "LICENSE").is_file()
        ):
            raise ValueError("source component provenance/license mismatch")
    if (root / "VERSION").read_text(encoding="ascii").strip() != data["version"]:
        raise ValueError("VERSION and toolkit.json disagree")
    return data


def selected_skills(data, requested):
    graph = {item["name"]: item["requires"] for item in data["skills"]}
    selected = set()

    def add(name):
        if name not in graph:
            raise ValueError(f"unknown skill: {name}")
        if name not in selected:
            selected.add(name)
            for dependency in graph[name]:
                add(dependency)

    for name in requested or graph:
        add(name)
    return sorted(selected)


def selected_resources(data, selected):
    return sorted(item["name"] for item in data.get("resources", []) if set(item["required_by"]) & set(selected))


def selection_reasons(data, requested, skills, resources):
    """Explain the already resolved selection without introducing new dependency rules."""
    parents: dict[str, set[str]] = {name: set() for name in [*skills, *resources]}
    for entry in data["skills"]:
        if entry["name"] in skills:
            for dependency in entry["requires"]:
                parents[dependency].add(entry["name"])
    for resource in data.get("resources", []):
        if resource["name"] in resources:
            parents[resource["name"]].update(set(resource["required_by"]).intersection(skills))
    reasons = {}
    for name in sorted(parents):
        if name in resources:
            kind = "shared-runtime" if parents[name] else "native-runtime"
        elif not requested:
            kind = "default"
        else:
            kind = "requested" if name in requested else "dependency"
        reasons[name] = {"kind": kind, "required_by": sorted(parents[name])}
    return reasons
