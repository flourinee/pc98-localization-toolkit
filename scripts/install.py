#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Deploy Git-managed skills with conflict checks and temporary transaction staging."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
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

def source_git(source):
    """A commit identifies the source only when it is the actual checkout root."""
    if not shutil.which("git"):
        return None
    def git(*args):
        result = subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True, encoding="utf-8")
        return result.stdout.strip() if result.returncode == 0 else None
    root = git("rev-parse", "--show-toplevel")
    if not root or Path(root).resolve() != source:
        return None
    revision = git("rev-parse", "--verify", "HEAD")
    status = git("status", "--porcelain")
    return {"revision": revision, "dirty": bool(status)} if revision and status is not None else None

def transaction_dir(target):
    # Sibling staging keeps directory renames on the same filesystem.
    target.parent.mkdir(parents=True, exist_ok=True)
    return inside(tempfile.mkdtemp(prefix=".pc98-install-", dir=target.parent), target.parent)

def receipt_for(target):
    path = target / RECEIPT
    if not path.exists():
        return None
    value = read_json(path)
    if value.get("format") not in {"pc98-toolkit-install-v1", "pc98-toolkit-install-v2"} or value.get("target") != str(target):
        raise ValueError("installation receipt does not match target")
    if not isinstance(value.get("installed"), dict) or not value["installed"]:
        raise ValueError("invalid installed inventory")
    for name in value["installed"]:
        if not NAME.fullmatch(name):
            raise ValueError("unsafe receipt skill name")
    if not set(value.get("resources", [])) <= set(value["installed"]):
        raise ValueError("resource set differs from installed components")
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
    if receipt and not (set(receipt["installed"]) - set(receipt.get("resources", []))) <= set(skills):
        raise ValueError("removing installed skills requires uninstall first")
    if receipt and set(receipt.get("resources", [])) - set(resources):
        raise ValueError("removing installed resources requires uninstall first")
    if receipt and current_drift(target, receipt) and not replace:
        raise ValueError("installed skills changed; copy desired edits into Git before using --replace to discard them")
    for name in selected:
        destination = inside(target / name, target)
        if destination.exists() and not destination.is_dir():
            raise ValueError(f"skill target is not a directory: {name}")
        if destination.exists() and (not receipt or name not in receipt["installed"]) and not replace:
            raise ValueError(f"existing unmanaged skill: {name}; --replace discards its current contents")
    source_inventories = {name: inventory(source / "skills" / name) for name in selected}
    updated = [name for name in selected if not (target / name).is_dir() or
               inventory(target / name) != source_inventories[name]]
    git_state = source_git(source)
    result = {"operation": "install", "target": str(target), "version": data["version"], "source_git": git_state,
              "skills": skills, "resources": resources, "updated_components": updated, "dry_run": dry_run}
    if dry_run:
        return result
    transaction = transaction_dir(target)
    stage = inside(transaction / "incoming", transaction)
    previous = []
    installed = []
    old_receipt = (target / RECEIPT).read_bytes() if receipt else None
    keep_recovery = False
    try:
        stage.mkdir()
        for name in updated:
            shutil.copytree(source / "skills" / name, stage / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            if inventory(stage / name) != source_inventories[name]:
                raise ValueError(f"staged copy differs: {name}")
        target.mkdir(parents=True, exist_ok=True)
        for name in updated:
            destination = inside(target / name, target)
            saved = inside(transaction / "previous" / name, transaction)
            if destination.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                destination.rename(saved)
                previous.append((destination, saved))
            (stage / name).rename(destination)
            installed.append((destination, stage / name))
        new_receipt = {
            "format": "pc98-toolkit-install-v2", "target": str(target),
            "version": data["version"], "source": str(source), "source_git": git_state,
            "installed": source_inventories,
            "resources": resources,
            "installed_utc": datetime.now(timezone.utc).isoformat(),
        }
        write_json(target / RECEIPT, new_receipt)
    except Exception:
        try:
            for destination, staged in reversed(installed):
                inside(destination, target).rename(inside(staged, transaction))
            for destination, saved in reversed(previous):
                inside(saved, transaction).rename(inside(destination, target))
            if old_receipt is not None:
                (target / RECEIPT).write_bytes(old_receipt)
        except Exception as error:
            keep_recovery = True
            raise OSError(f"rollback incomplete; transaction files retained at {transaction}") from error
        raise
    finally:
        if not keep_recovery:
            shutil.rmtree(inside(transaction, target.parent))
    result["receipt"] = str(target / RECEIPT)
    return result

def verify(target):
    receipt = receipt_for(target)
    if receipt is None:
        raise ValueError("no toolkit installation receipt")
    drift = current_drift(target, receipt)
    return {"operation": "verify", "target": str(target), "version": receipt["version"], "source_git": receipt.get("source_git"), "changed_skills": drift, "ok": not drift}

def uninstall(target, force=False, dry_run=False):
    receipt = receipt_for(target)
    if receipt is None:
        raise ValueError("no toolkit installation receipt")
    drift = current_drift(target, receipt)
    if drift and not force:
        raise ValueError("installed files changed; copy desired edits into Git before using --force to discard them")
    result = {"operation": "uninstall", "target": str(target), "skills": sorted(receipt["installed"]), "dry_run": dry_run}
    if dry_run:
        return result
    transaction = transaction_dir(target)
    removed = []
    keep_recovery = False
    try:
        for name in receipt["installed"]:
            installed = inside(target / name, target)
            saved = inside(transaction / "uninstalled" / name, transaction)
            if installed.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                installed.rename(saved)
                removed.append((installed, saved))
        (target / RECEIPT).rename(transaction / RECEIPT)
    except Exception:
        try:
            for installed, saved in reversed(removed):
                inside(saved, transaction).rename(inside(installed, target))
        except Exception as error:
            keep_recovery = True
            raise OSError(f"rollback incomplete; transaction files retained at {transaction}") from error
        raise
    finally:
        if not keep_recovery:
            shutil.rmtree(inside(transaction, target.parent))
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
            child.add_argument("--replace", action="store_true", help="Discard unmanaged or edited installed files; source history belongs in Git")
        elif command == "uninstall":
            child.add_argument("--force", action="store_true", help="Remove edited installed files without retaining copies")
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
