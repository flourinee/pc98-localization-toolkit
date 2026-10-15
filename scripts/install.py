#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Install, verify or uninstall a flat skill bundle with backups and conflict checks."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from bundle import ROOT, NAME, inventory, load_bundle, read_json, selected_skills, selected_resources, write_json

RECEIPT = ".pc98-toolkit-install.json"

def target_path(value=None):
    if value is None:
        codex = os.environ.get("CODEX_HOME")
        value = (Path(codex) if codex else Path.home() / ".codex") / "skills"
    path = Path(value).expanduser().resolve()
    if path == Path(path.anchor):
        raise ValueError("a filesystem root cannot be an installation target")
    return path

def inside(path, root):
    result = Path(path).resolve()
    if not result.is_relative_to(Path(root).resolve()):
        raise ValueError(f"path leaves its expected directory: {path}")
    return result

def backup_base(target):
    key = hashlib.sha256(str(target).encode("utf-8")).hexdigest()[:12]
    return target.parent / "pc98-toolkit-backups" / key

def new_backup(target):
    base = backup_base(target)
    base.mkdir(parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-"), dir=base))
    return inside(path, base)

def receipt_for(target):
    path = target / RECEIPT
    if not path.exists():
        return None
    value = read_json(path)
    if value.get("format") != "pc98-toolkit-install-v1" or value.get("target") != str(target):
        raise ValueError("installation receipt does not match target")
    if not isinstance(value.get("installed"), dict) or not value["installed"]:
        raise ValueError("invalid installed inventory")
    for name in value["installed"]:
        if not NAME.fullmatch(name):
            raise ValueError("unsafe receipt skill name")
    if set(value.get("originals", {})) != set(value["installed"]):
        raise ValueError("original backup set differs from installed skills")
    if not set(value.get("resources", [])) <= set(value["installed"]):
        raise ValueError("resource set differs from installed components")
    for entry in value["originals"].values():
        if entry is not None:
            inside(Path(entry["path"]), backup_base(target))
    return value

def current_drift(target, receipt):
    issues = []
    for name, expected in receipt["installed"].items():
        path = inside(target / name, target)
        if not path.is_dir() or inventory(path) != expected:
            issues.append(name)
    return issues

def install(source, target, requested=(), replace=False, dry_run=False):
    source = Path(source).resolve()
    data = load_bundle(source)
    skills = selected_skills(data, requested)
    resources = selected_resources(data, skills)
    selected = sorted(skills + resources)
    if target == source / "skills" or target.is_relative_to(source / "skills"):
        raise ValueError("install target must differ from the source skills")
    receipt = receipt_for(target)
    if receipt and set(receipt["installed"]) - set(receipt.get("resources", [])) != set(skills):
        raise ValueError("changing the installed selection requires uninstall first")
    if receipt and set(receipt.get("resources", [])) - set(resources):
        raise ValueError("removing installed resources requires uninstall first")
    if receipt and current_drift(target, receipt) and not replace:
        raise ValueError("installed skills changed; inspect them or use --replace to back them up")
    for name in selected:
        destination = inside(target / name, target)
        if destination.exists() and not destination.is_dir():
            raise ValueError(f"skill target is not a directory: {name}")
        if destination.exists() and (not receipt or name not in receipt["installed"]) and not replace:
            raise ValueError(f"existing unmanaged skill: {name}; --replace preserves a backup")
    source_inventories = {name: inventory(source / "skills" / name) for name in selected}
    result = {"operation": "install", "target": str(target), "version": data["version"], "skills": skills, "resources": resources, "dry_run": dry_run}
    if dry_run:
        return result
    backup = new_backup(target)
    stage = inside(backup / "incoming", backup)
    stage.mkdir()
    for name in selected:
        shutil.copytree(source / "skills" / name, stage / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        if inventory(stage / name) != source_inventories[name]:
            raise ValueError(f"staged copy differs: {name}")
    target.mkdir(parents=True, exist_ok=True)
    originals = dict(receipt["originals"]) if receipt else {}
    previous = []
    installed = []
    old_receipt = (target / RECEIPT).read_bytes() if receipt else None
    try:
        for name in selected:
            destination = inside(target / name, target)
            saved = inside(backup / "previous" / name, backup)
            if destination.exists():
                existing_hashes = inventory(destination)
                saved.parent.mkdir(parents=True, exist_ok=True)
                destination.rename(saved)
                previous.append((destination, saved))
                if name not in originals:
                    originals[name] = {"path": str(saved), "files": existing_hashes}
            elif name not in originals:
                originals[name] = None
            (stage / name).rename(destination)
            installed.append((destination, stage / name))
        new_receipt = {
            "format": "pc98-toolkit-install-v1", "target": str(target),
            "version": data["version"], "source": str(source),
            "installed": source_inventories, "originals": originals,
            "resources": resources,
            "installed_utc": datetime.now(timezone.utc).isoformat(),
        }
        write_json(target / RECEIPT, new_receipt)
    except Exception:
        for destination, staged in reversed(installed):
            inside(destination, target).rename(inside(staged, backup))
        for destination, saved in reversed(previous):
            inside(saved, backup).rename(inside(destination, target))
        if old_receipt is not None:
            (target / RECEIPT).write_bytes(old_receipt)
        raise
    result.update(backup=str(backup), receipt=str(target / RECEIPT))
    return result

def verify(target):
    receipt = receipt_for(target)
    if receipt is None:
        raise ValueError("no toolkit installation receipt")
    drift = current_drift(target, receipt)
    return {"operation": "verify", "target": str(target), "version": receipt["version"], "changed_skills": drift, "ok": not drift}

def uninstall(target, force=False, dry_run=False):
    receipt = receipt_for(target)
    if receipt is None:
        raise ValueError("no toolkit installation receipt")
    drift = current_drift(target, receipt)
    if drift and not force:
        raise ValueError("installed files changed; inspect them or use --force to preserve them in the uninstall backup")
    for original in receipt["originals"].values():
        if original is not None:
            path = inside(original["path"], backup_base(target))
            if not path.is_dir() or inventory(path) != original["files"]:
                raise ValueError("original backup is missing or changed")
    result = {"operation": "uninstall", "target": str(target), "skills": sorted(receipt["installed"]), "dry_run": dry_run}
    if dry_run:
        return result
    backup = new_backup(target)
    removed, restored = [], []
    try:
        for name in receipt["installed"]:
            installed = inside(target / name, target)
            saved = inside(backup / "uninstalled" / name, backup)
            if installed.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                installed.rename(saved)
                removed.append((installed, saved))
            original = receipt["originals"][name]
            if original is not None:
                source = inside(original["path"], backup_base(target))
                source.rename(installed)
                restored.append((source, installed))
        (target / RECEIPT).rename(backup / RECEIPT)
    except Exception:
        for source, installed in reversed(restored):
            installed.rename(source)
        for installed, saved in reversed(removed):
            saved.rename(installed)
        raise
    result["backup"] = str(backup)
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("install", "verify", "uninstall"):
        child = sub.add_parser(command)
        child.add_argument("--target", type=Path)
        if command != "verify":
            child.add_argument("--dry-run", action="store_true")
        if command == "install":
            child.add_argument("--source", type=Path, default=ROOT)
            child.add_argument("--skill", action="append", default=[])
            child.add_argument("--replace", action="store_true")
        elif command == "uninstall":
            child.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        target = target_path(args.target)
        if args.command == "install":
            result = install(args.source, target, args.skill, args.replace, args.dry_run)
        elif args.command == "uninstall":
            result = uninstall(target, args.force, args.dry_run)
        else:
            result = verify(target)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok", True) else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))

if __name__ == "__main__":
    raise SystemExit(main())
