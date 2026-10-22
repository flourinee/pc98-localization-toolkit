# SPDX-License-Identifier: GPL-2.0-only
"""Small source-bundle primitives shared by local installation and release tools."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ROOT_FILES = {
    ".gitignore", ".gitattributes", "AGENTS.md", "VERSION", "LICENSE", "NOTICE.md",
    "THIRD_PARTY_NOTICES.md", "README.md", "README.en.md", "CHANGELOG.md",
    "requirements.txt", "requirements-dev.txt", "config.example.json",
    "toolkit.json", "third_party.json", "run-options.example.json",
}
SOURCE_DIRS = {".github", "skills", "scripts", "tests", "examples", "docs", "LICENSES", "components"}
COMPONENT_TRANSIENT_DIRS = {".git", ".artifacts", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build"}
COMPONENT_ARTIFACT_SUFFIXES = {".exe", ".dll", ".idb", ".i64", ".id0", ".id1", ".id2", ".nam", ".til", ".zip", ".pyc", ".pyo"}


def component_source_files(directory: Path):
    """Source components may produce native test outputs; keep them out of releases."""
    for parent, directories, names in os.walk(directory):
        for name in directories:
            if (Path(parent) / name).is_symlink():
                raise ValueError("component source cannot follow directory links")
        directories[:] = sorted(name for name in directories if name not in COMPONENT_TRANSIENT_DIRS and
                                not name.startswith(".venv") and not name.endswith(".egg-info"))
        for name in sorted(names):
            path = Path(parent) / name
            if path.is_symlink():
                raise ValueError("component source cannot follow file links")
            if path.suffix.lower() not in COMPONENT_ARTIFACT_SUFFIXES and name not in {".env", "config.local.json"} and not name.startswith(".env."):
                yield path

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    if temp.exists():
        raise FileExistsError(temp)
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)

def inventory(folder: Path) -> dict[str, str]:
    """Reject links; ignore interpreter caches, but retain unexpected user files."""
    result = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"symbolic links are not source/installation files: {path}")
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if path.is_file():
            result[path.relative_to(folder).as_posix()] = sha256(path)
    return result

def source_files(root: Path) -> list[Path]:
    result = []
    for child in sorted(root.iterdir()):
        if child.name == "components":
            if child.is_symlink():
                raise ValueError("source components cannot be a symbolic link")
            candidates = list(component_source_files(child))
        elif child.name in SOURCE_DIRS:
            candidates = [child, *sorted(child.rglob('*'))]
        elif child.name in ROOT_FILES:
            candidates = [child]
        else:
            continue
        for path in candidates:
            relative = path.relative_to(root)
            if '__pycache__' in relative.parts or path.suffix == '.pyc':
                continue
            if path.is_symlink():
                raise ValueError(f'source archive cannot follow a link: {relative}')
            if path.is_file():
                result.append(path)
    return sorted(result)

def load_bundle(root: Path):
    data = read_json(root / "toolkit.json")
    if data.get("format") != "pc98-skill-bundle-v1":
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
    resource_names = [item["name"] for item in resources]
    if len(resource_names) != len(set(resource_names)):
        raise ValueError("duplicate resource names")
    for item in resources:
        name = item["name"]
        if not NAME.fullmatch(name) or name in graph or not set(item["required_by"]) <= set(graph):
            raise ValueError("invalid resource/dependency")
        directory = root / "skills" / name
        if not directory.is_dir() or (directory / "SKILL.md").exists():
            raise ValueError("resources must exist without an extra skill entrypoint")
    components = data.get("source_components", [])
    if len({item["name"] for item in components}) != len(components):
        raise ValueError("duplicate source component")
    for item in components:
        if not NAME.fullmatch(item["name"]) or item.get("path") != "components/" + item["name"]:
            raise ValueError("invalid source component path")
        directory = root / item["path"]
        provenance = read_json(directory / "UPSTREAM.json")
        if provenance.get("component") != item["name"] or provenance.get("license") != item.get("license") or not (directory / "LICENSE").is_file():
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
