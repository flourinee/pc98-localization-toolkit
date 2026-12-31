#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate a portable public bundle without depending on private/system skills."""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import yaml
from bundle import ROOT, ROOT_FILES, SOURCE_DIRS, load_bundle, read_json, sha256, source_files

TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".conf",
    ".ini",
    ".in",
    ".lock",
    ".c",
    ".h",
    ".cpp",
    ".cs",
    ".hpp",
    ".cmake",
}
PRIVATE_PATH = re.compile(
    r"(?i)(?:[a-z]:[\\/]+Users[\\/]+[A-Za-z0-9_. -]+"
    r"|/(?:Users|home)/[A-Za-z0-9_.-]+"
    r"|\.codex[\\/]+(?:tmp|skill-backups)[\\/])"
)
CREDENTIAL = re.compile(r"\b(?:ghp_|github_pat_|sk-proj-)[A-Za-z0-9_]{20,}")
FORBIDDEN = {".exe", ".dll", ".idb", ".i64", ".hdi", ".fdi", ".d88", ".pyc", ".pyd", ".so", ".o", ".a", ".obj"}


def shared_option(key, spec):
    """Canonicalize only executable constraints, retaining JSON scalar types."""
    from pc98_toolkit.options import validate_value

    if (
        not isinstance(spec, dict)
        or "default" not in spec
        or spec.get("type") not in ("boolean", "integer", "number", "string", "strings")
    ):
        raise ValueError(f"{key}: incomplete option definition")
    baseline = {field: spec.get(field, False) for field in ("nullable", "path")}
    if not all(type(v) is bool for v in baseline.values()):
        raise ValueError(f"{key}: nullable and path must be booleans")
    baseline.update(default=spec["default"], type=spec["type"])
    for field in ("minimum", "maximum"):
        if field in spec:
            value = spec[field]
            if spec["type"] not in ("integer", "number") or type(value) not in (float, int) or not math.isfinite(value):
                raise ValueError(f"{key}: invalid {field}")
            baseline[field] = value
    if spec.get("minimum", -math.inf) > spec.get("maximum", math.inf):
        raise ValueError(f"{key}: inverted bounds")
    if "choices" in spec:
        choices = spec["choices"]
        if not isinstance(choices, list) or not choices:
            raise ValueError(f"{key}: empty or invalid choices")
        for item in choices:
            validate_value(key, [item] if spec["type"] == "strings" else item, dict(spec, nullable=False))
        encoded = sorted(json.dumps(v) for v in choices)
        if len(set(encoded)) != len(choices):
            raise ValueError(f"{key}: duplicate choices")
        baseline["choices"] = encoded
    validate_value(key, spec["default"], spec)
    return {k: json.dumps(v, sort_keys=True) for k, v in baseline.items()}


def check_shared_options(options, project):
    for key, spec in options.items():
        if key not in project:
            continue
        # Compare encoded defaults first so a boolean cannot masquerade as 0 or 1.
        if not isinstance(spec, dict) or json.dumps(spec.get("default")) != project[key]["default"]:
            raise ValueError(f"{key}: default differs from project catalog")
        local = shared_option(key, spec)
        common = project[key]
        mismatch = sorted(k for k in common.keys() | local.keys() if common.get(k) != local.get(k))
        if mismatch:
            raise ValueError(f"{key}: {', '.join(mismatch)} differs from project catalog")


def _validate_option_catalogs(root, data, names, problems):
    sys.path.insert(0, str(root / "skills" / "pc98-runtime"))
    from pc98_options import resolve, resolve_one
    from pc98_toolkit.options import RUN_OPTION_KEYS, TRANSLATION_OPTION_KEYS, project_catalog

    try:
        project_defaults = read_json(root / "skills/pc98-runtime/pc98_toolkit/project_options.json")
        if not isinstance(project_defaults, dict) or set(project_defaults) != set(
            RUN_OPTION_KEYS + TRANSLATION_OPTION_KEYS
        ):
            raise ValueError("project options differ from the resolver keys")
        project_defaults = {key: shared_option(key, spec) for key, spec in project_defaults.items()}
    except (OSError, ValueError) as error:
        problems.append(f"invalid project catalog: {error}")
        # The bundle has already failed validation, but still diagnose independent skill problems.
        project_defaults = {k: shared_option(k, spec) for k, spec in project_catalog().items()} if root != ROOT else {}
    unbound = set(project_defaults)
    pins = [
        s
        for s in (root / "requirements.in").read_text("ascii").splitlines()
        if s.lower().startswith(("pillow==", "fonttools=="))
    ]
    if pins != (root / "skills/pc98-runtime/pc98_toolkit/font-requirements.in").read_text("ascii").splitlines():
        problems.append("font packaging pins disagree with requirements.in")
    try:
        resolve(root / "run-options.example.json", root / "skills")
    except (OSError, ValueError) as error:
        problems.append(f"invalid project run-option example: {error}")
    for item in data["skills"]:
        if item["kind"] == "pc98":
            _validate_one_skill_catalog(root, item["name"], names, project_defaults, unbound, resolve_one, problems)
    if unbound:
        problems.append("project options not exposed by a skill: " + ", ".join(sorted(unbound)))


def _validate_one_skill_catalog(root, skill_name, names, project_defaults, unbound, resolve_one, problems):
    try:
        folder = root / "skills" / skill_name
        catalog = read_json(folder / "config" / "options.json")
        defaults = read_json(folder / "config" / "defaults.json")
        unbound.difference_update(catalog["options"])
        check_shared_options(catalog["options"], project_defaults)
        resolve_one(folder / "config" / "defaults.json", root / "skills")
        expected_defaults = {k: v["default"] for k, v in catalog["options"].items()}
        if (
            json.dumps(defaults.get("options"), sort_keys=True) != json.dumps(expected_defaults, sort_keys=True)
            or defaults.get("context") != {}
        ):
            raise ValueError("shipped defaults disagree with catalog")
        for name, tool in catalog["tools"].items():
            script = name.split(":")[0]
            if not any((folder / path / script).is_file() for path in ("scripts", "assets/common")):
                raise ValueError(f"missing configured tool: {script}")
            if not set(tool.get("arguments", {}).values()) <= set(catalog["options"]):
                raise ValueError(f"unknown bound option: {name}")
            if not set(tool.get("context", {}).values()) <= set(catalog.get("context", {})):
                raise ValueError(f"unknown bound context: {name}")
        for shared, keys in catalog.get("shared", {}).items():
            if shared not in names or not set(keys) <= set(catalog["options"]):
                raise ValueError(f"invalid shared handoff: {shared}")
    except (OSError, ValueError) as error:
        problems.append(f"{skill_name}: invalid options: {error}")


def _validate_skill_metadata(root, names, problems):
    for name in sorted(names):
        directory = root / "skills" / name
        text = (directory / "SKILL.md").read_text(encoding="utf-8")
        match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        if not match:
            problems.append(f"{name}: missing YAML frontmatter")
            continue
        front = yaml.safe_load(match.group(1))
        if (
            not isinstance(front, dict)
            or front.get("name") != name
            or not isinstance(front.get("description"), str)
            or not 1 <= len(front["description"]) <= 1024
        ):
            problems.append(f"{name}: invalid name/description")
        if re.search(r"^\[TODO:", text, re.M):
            problems.append(f"{name}: unfinished scaffold")
        ui_path = directory / "agents" / "openai.yaml"
        if not ui_path.is_file():
            problems.append(f"{name}: missing UI metadata")
        else:
            ui = yaml.safe_load(ui_path.read_text(encoding="utf-8"))
            interface = ui.get("interface", {})
            if "$" + name not in interface.get("default_prompt", ""):
                problems.append(f"{name}: default prompt does not identify skill")
            if not 25 <= len(interface.get("short_description", "")) <= 64:
                problems.append(f"{name}: short description length")


def _validate_source_file(root, path, protected, problems):
    relative = path.relative_to(root).as_posix()
    if path.suffix.lower() in FORBIDDEN or path.name in {".env", "config.local.json"}:
        problems.append(f"excluded artifact in public source: {relative}")
    if path.stat().st_size >= 100 * 1024 * 1024:
        problems.append(f"oversized GitHub source file: {relative}")
    if path.suffix.lower() not in TEXT_SUFFIXES or relative in protected:
        return
    if b"\r\n" in path.read_bytes():
        problems.append(f"authored text should use LF: {relative}")
    text = path.read_text(encoding="utf-8-sig")
    if PRIVATE_PATH.search(text):
        problems.append(f"personal absolute path in {relative}")
    if CREDENTIAL.search(text):
        problems.append(f"credential-shaped literal in {relative}")
    if path.suffix == ".py":
        try:
            compile(text, relative, "exec")
        except SyntaxError as error:
            problems.append(f"Python syntax: {relative}:{error.lineno}: {error.msg}")
    if path.suffix == ".json":
        try:
            json.loads(text)
        except ValueError as error:
            problems.append(f"invalid JSON: {relative}: {error}")
    if path.suffix in {".yaml", ".yml"}:
        try:
            yaml.safe_load(text)
        except yaml.YAMLError as error:
            problems.append(f"invalid YAML: {relative}: {error}")
    if path.suffix == ".md":
        for target in re.findall(r"\]\(([^)]+)\)", text):
            target = target.strip("<>").split("#")[0]
            if not target or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
                continue
            destination = (path.parent / target).resolve()
            if not destination.is_relative_to(root) or not destination.exists():
                problems.append(f"missing/nonportable link in {relative}: {target}")


def _validate_git_tracked(root, problems):
    command = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True)
    for name in command.stdout.decode("utf-8").split("\0"):
        if not name:
            continue
        parts = Path(name).parts
        if parts[0] not in SOURCE_DIRS and name not in ROOT_FILES:
            problems.append(f"unexpected tracked file: {name}")
        if Path(name).suffix.lower() in FORBIDDEN:
            problems.append(f"excluded artifact is tracked: {name}")
        if any(p in {".venv", ".artifacts", "__pycache__", "dist", "work", "runs", "outputs"} for p in parts):
            problems.append(f"local artifact is tracked: {name}")


def validate(root=ROOT, check_git=True, source_manifest=None):
    root = Path(root).resolve()
    problems = []
    data = load_bundle(root)
    for name in ROOT_FILES:
        if not (root / name).is_file():
            problems.append(f"missing public root file: {name}")
    names = {entry["name"] for entry in data["skills"]}
    resources = {entry["name"] for entry in data.get("resources", [])}
    if len([s for s in data["skills"] if s["kind"] == "pc98"]) != 10:
        problems.append("expected ten primary PC-98 skills")
    if len([s for s in data["skills"] if s["kind"] == "shared"]) != 4:
        problems.append("expected four shared dependencies")
    if {p.name for p in (root / "skills").iterdir() if p.is_dir() and p.name != "__pycache__"} != names | resources:
        problems.append("skills directory differs from bundle manifest")
    _validate_option_catalogs(root, data, names, problems)
    _validate_skill_metadata(root, names, problems)
    third_party = read_json(root / "third_party.json")
    protected = set()
    for entry in [item for component in third_party["components"] for item in component["files"]] + third_party[
        "license_copies"
    ]:
        relative = entry["path"]
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            problems.append(f"missing/unsafe third-party source: {relative}")
            continue
        protected.add(relative)
        if sha256(path) != entry["sha256"] or path.stat().st_size != entry["bytes"]:
            problems.append(f"third-party source hash/size mismatch: {relative}")
    files = source_files(root, source_manifest=source_manifest)
    if "Version 2, June 1991" not in (root / "LICENSE").read_text(encoding="utf-8"):
        problems.append("root GPL v2 license missing")
    for path in files:
        _validate_source_file(root, path, protected, problems)
    if check_git and (root / ".git").exists():
        _validate_git_tracked(root, problems)
    return {
        "ok": not problems,
        "skills": len(names),
        "source_files": len(files),
        "third_party_files": len(protected),
        "problems": problems,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        result = validate(args.root)
        rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 0 if result["ok"] else 1
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
