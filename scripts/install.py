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
import sys
import tempfile

from bundle import (NAME, ROOT, inventory, load_bundle, native_revision, read_json, selected_resources,
                    selected_skills, sha256, source_files, write_json)
from pc98_toolkit import native

RECEIPT = ".pc98-toolkit-install.json"


def target_path(value=None):
    if value is None:
        codex = os.environ.get("CODEX_HOME")
        value = (Path(codex) if codex else Path.home() / ".codex") / "skills"
    path = Path(value).expanduser().resolve()
    if path == Path(path.anchor):
        raise ValueError("a filesystem root cannot be an installation target")
    return path


def source_git(source):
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
    target.parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=".pc98-install-", dir=target.parent))


def receipt_for(target):
    path = target / RECEIPT
    if not path.exists():
        return None
    value = read_json(path)
    if value.get("format") not in {"pc98-toolkit-install-v1", "pc98-toolkit-install-v2"} or value.get("target") != str(target):
        raise ValueError("installation receipt does not match target")
    if not isinstance(value.get("installed"), dict) or not value["installed"] or any(not NAME.fullmatch(n) for n in value["installed"]):
        raise ValueError("invalid installed inventory")
    if not set(value.get("resources", [])) <= set(value["installed"]):
        raise ValueError("resource set differs from installed components")
    return value


def current_drift(target, receipt):
    return [
        name for name, expected in receipt["installed"].items()
        if not (target / name).is_dir() or inventory(target / name) != expected
    ]


def native_payload(manifest, state):
    manifest = Path(manifest).absolute()
    if manifest.name != native.MANIFEST or manifest.is_symlink() or manifest.parent.is_symlink():
        raise ValueError("expected a local native-manifest.json without links")
    directory = manifest.parent
    binary = directory / native.FILENAME
    if {p.name for p in directory.iterdir()} != {manifest.name, binary.name} or binary.is_symlink():
        raise ValueError("unexpected native package contents")
    data = read_json(manifest)
    if not isinstance(data, dict) or not native.compatible(data):
        raise ValueError("incompatible native API, platform or Python ABI")
    if not state or state.get('dirty') is not False or not state.get('revision') or state != data.get('source_git'):
        raise ValueError("native package requires matching clean source revision")
    if sha256(binary) != data.get('sha256'):
        raise ValueError("native package binary hash mismatch")
    return {f"pc98_toolkit/{p.name}": p for p in (manifest, binary)}


def probe_runtime(runtime):
    result = subprocess.run([sys.executable, '-I', '-B', '-c',
                             'import sys; sys.path.insert(0,sys.argv[1]); '
                             'from pc98_toolkit.native import selftest; selftest()', str(runtime)],
                            capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise ValueError(f"staged native self-test failed ({result.returncode}): {result.stderr}")


def install(source, target, requested=(), replace=False, dry_run=False, native_manifest=None):
    source = Path(source).resolve()
    data = load_bundle(source)
    skills = selected_skills(data, requested)
    resources = selected_resources(data, skills)
    if target == source / "skills" or target.is_relative_to(source / "skills"):
        raise ValueError("install target must differ from the source skills")
    receipt = receipt_for(target)
    if 'pc98-runtime' not in resources and (native_manifest or (
            receipt and 'pc98-runtime' in receipt.get('resources', []) and 'game-compression-codecs' in skills)):
        if 'game-compression-codecs' not in skills:
            raise ValueError("selection does not use the native runtime")
        resources.append('pc98-runtime')
    selected = sorted(skills + resources)
    if receipt and not (set(receipt["installed"]) - set(receipt.get("resources", []))) <= set(skills):
        raise ValueError("removing installed skills requires uninstall first")
    if receipt and set(receipt.get("resources", [])) - set(resources):
        raise ValueError("removing installed resources requires uninstall first")
    if receipt and current_drift(target, receipt) and not replace:
        raise ValueError("installed skills changed; copy desired edits into Git before using --replace to discard them")
    for name in selected:
        destination = target / name
        if destination.exists() and not destination.is_dir():
            raise ValueError(f"skill target is not a directory: {name}")
        if destination.exists() and (not receipt or name not in receipt["installed"]) and not replace:
            raise ValueError(f"existing unmanaged skill: {name}; --replace discards its current contents")
    revision = native_revision if native_manifest else source_git
    git_state = revision(source)
    payload = native_payload(native_manifest, git_state) if native_manifest else {}
    source_inventories = {name: inventory(source / "skills" / name) for name in selected}
    runtime = source_inventories.get("pc98-runtime", {})
    if any(p.endswith(('.so', '.pyd', '.dll', '/' + native.MANIFEST)) for p in runtime):
        raise ValueError("native binaries must be supplied separately from the runtime source")
    if payload:
        tracked = set(source_files(source))
        for name, files in source_inventories.items():
            if any(source / 'skills' / name / p not in tracked for p in files):
                raise ValueError(f"untracked deployment inputs in {name}")
        runtime.update({dest: sha256(path) for dest, path in payload.items()})
    if git_state and revision(source) != git_state:
        raise ValueError('source checkout changed while collecting installation inputs')
    updated = [name for name in selected if not (target / name).is_dir() or inventory(target / name) != source_inventories[name]]
    result = {
        "operation": "install", "target": str(target), "version": data["version"], "source_git": git_state,
        "skills": skills, "resources": resources, "updated_components": updated, "dry_run": dry_run,
        "native": bool(payload),
        "remove_native": bool(not payload and (target / "pc98-runtime/pc98_toolkit" / native.MANIFEST).is_file()),
    }
    if dry_run:
        return result
    transaction = transaction_dir(target)
    stage = transaction / "incoming"
    previous = []
    installed = []
    old_receipt = (target / RECEIPT).read_bytes() if receipt else None
    keep_recovery = False
    try:
        stage.mkdir()
        for name in updated:
            shutil.copytree(source / "skills" / name, stage / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            if name == 'pc98-runtime' and payload:
                for dest, path in payload.items():
                    shutil.copyfile(path, stage / name / dest)
            if inventory(stage / name) != source_inventories[name]:
                raise ValueError(f"source changed while staging {name}")
            if name == 'pc98-runtime' and payload:
                probe_runtime(stage / name)
        target.mkdir(parents=True, exist_ok=True)
        for name in updated:
            destination = target / name
            saved = transaction / "previous" / name
            if destination.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                destination.rename(saved)
                previous.append((destination, saved))
            (stage / name).rename(destination)
            installed.append((destination, stage / name))
        new_receipt = {
            "format": "pc98-toolkit-install-v2",
            "target": str(target),
            "version": data["version"],
            "source": str(source),
            "source_git": git_state,
            "installed": source_inventories,
            "resources": resources,
            "installed_utc": datetime.now(timezone.utc).isoformat(),
        }
        write_json(target / RECEIPT, new_receipt)
    except Exception:
        try:
            for destination, staged in reversed(installed):
                destination.rename(staged)
            for destination, saved in reversed(previous):
                saved.rename(destination)
            if old_receipt is not None:
                (target / RECEIPT).write_bytes(old_receipt)
        except Exception as error:
            keep_recovery = True
            raise OSError(f"rollback incomplete; transaction files retained at {transaction}") from error
        raise
    finally:
        if not keep_recovery:
            shutil.rmtree(transaction)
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
            installed = target / name
            saved = transaction / "uninstalled" / name
            if installed.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                installed.rename(saved)
                removed.append((installed, saved))
        (target / RECEIPT).rename(transaction / RECEIPT)
    except Exception:
        try:
            for installed, saved in reversed(removed):
                saved.rename(installed)
        except Exception as error:
            keep_recovery = True
            raise OSError(f"rollback incomplete; transaction files retained at {transaction}") from error
        raise
    finally:
        if not keep_recovery:
            shutil.rmtree(transaction)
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
            child.add_argument("--native-manifest", type=Path, help="Trusted local native-manifest.json and extension")
            child.add_argument("--replace", action="store_true", help="Discard unmanaged or edited installed files")
        elif command == "uninstall":
            child.add_argument("--force", action="store_true", help="Remove edited installed files without retaining copies")
    args = parser.parse_args()
    try:
        target = target_path(args.target)
        if args.command == "install":
            result = install(args.source, target, args.skill, args.replace, args.dry_run, args.native_manifest)
        elif args.command == "uninstall":
            result = uninstall(target, args.force, args.dry_run)
        else:
            result = verify(target)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok", True) else 1
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
