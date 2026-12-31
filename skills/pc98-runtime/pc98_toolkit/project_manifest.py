#!/usr/bin/env python3
"""Dependency-aware, hash-bound localization and asset project manifests (v2/v1 reader)."""

from __future__ import annotations

import argparse
import copy
import json
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast

from . import audit_ops as op_static
from . import report_logs, text_manifest
from .contracts import (
    Artifact,
    ArtifactHistory,
    GateResult,
    ProjectInfo,
    ProjectManifest,
    ProjectReport,
    RunOptions,
    Stage,
    StageStatus,
    check_fields,
)
from .errors import ManifestError as ManifestError
from .errors import ToolkitError
from .io import CLI_ERRORS, atomic_json, digest, read_json, sha256_file
from .options import (
    RUN_OPTION_KEYS,
    TRANSLATION_OPTION_KEYS,
    ConfiguredParser,
    configured_args,
    validate_project_options,
)
from .project_vcs import ensure as ensure_project_vcs
from .stage_evidence import StageChecks

FORMAT = "pc98-localization-project-v2"
LEGACY = "pc98-localization-project-v1"
DEPENDENCIES = {
    "baseline": [],
    "unpack": ["baseline"],
    "engine_spec": ["unpack"],
    "extract": ["engine_spec"],
    "terminology": ["extract"],
    "translate": ["terminology"],
    "polish": ["translate"],
    "font": ["polish"],
    "pack": ["font"],
    "parser_verify": ["pack"],
    "playtest": ["parser_verify"],
    "release": ["playtest"],
}
WORKFLOWS = {
    "localization": DEPENDENCIES,
    "music": {
        "baseline": [],
        "music_rebuild": ["baseline"],
        "audio_verify": ["music_rebuild"],
        "release": ["audio_verify"],
    },
    "images": {
        "baseline": [],
        "image_rebuild": ["baseline"],
        "native_verify": ["image_rebuild"],
        "playtest": ["native_verify"],
        "release": ["playtest"],
    },
    "font": {"baseline": [], "font": ["baseline"], "font_verify": ["font"], "release": ["font_verify"]},
    "disk": {
        "baseline": [],
        "disk_extract": ["baseline"],
        "disk_pack": ["disk_extract"],
        "disk_verify": ["disk_pack"],
        "release": ["disk_verify"],
    },
}
STATUSES = {"pending", "in_progress", "complete", "blocked", "stale"}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256(path: str | Path) -> str:
    return sha256_file(path).upper()


def _validate(data: ProjectManifest) -> None:
    validate_shape(data)
    validate_graph(graph(data))
    validate_graph({k: v["sources"] for k, v in data["artifacts"].items()})


def _read_revision(path: str | Path) -> tuple[ProjectManifest, str]:
    raw = Path(path).read_bytes()
    data = json.loads(raw.decode("utf-8-sig"))
    _validate(data)
    return data, digest(raw)


def load(path: str | Path) -> ProjectManifest:
    return _read_revision(path)[0]


def _strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value) and len(value) == len(set(value))


def _hash(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9A-Fa-f]{64}", value) is not None


def _valid_snapshot(value: object) -> bool:
    return isinstance(value, dict) and all(
        isinstance(key, str) and key and (v is None or _hash(v)) for key, v in value.items()
    )


def _validate_artifact(role: str, artifact: object, *, legacy: bool = False) -> None:
    if (
        not isinstance(artifact, dict)
        or not isinstance(artifact.get("path"), str)
        or not artifact["path"]
        or type(artifact.get("bytes")) is not int
        or artifact["bytes"] < 0
        or not _hash(artifact.get("sha256"))
    ):
        raise ManifestError(f"{role}: invalid artifact identity")
    if not _strings(artifact.get("sources")) or (not legacy and not _valid_snapshot(artifact.get("source_hashes"))):
        raise ManifestError(f"{role}: invalid artifact sources")
    if not legacy:
        check_fields(artifact, Artifact, role)
        if not isinstance(artifact.get("registered_utc", ""), str):
            raise ManifestError(f"{role}: invalid registered_utc")


def _validate_history(history: object) -> None:
    if not isinstance(history, list):
        raise ManifestError("artifact_history must be an array")
    for index, row in enumerate(history):
        label = f"artifact_history[{index}]"
        if not isinstance(row, dict) or not isinstance(row.get("role"), str):
            raise ManifestError(f"{label}: invalid artifact history role")
        check_fields(row, ArtifactHistory, label)
        _validate_artifact(label, row.get("entry"))


def _validate_stage(name: str, stage: object, *, legacy: bool) -> None:
    if not isinstance(stage, dict) or not isinstance(stage.get("status"), str) or stage["status"] not in STATUSES:
        raise ManifestError(f"{name}: invalid stage status")
    if not _strings(stage.get("evidence")) or (
        not legacy and (not _strings(stage.get("depends_on")) or not _valid_snapshot(stage.get("input_hashes")))
    ):
        raise ManifestError(f"{name}: invalid stage evidence or dependencies")
    if not legacy:
        check_fields(stage, Stage, name)
        if not isinstance(stage.get("updated_utc"), (str, type(None))) or not isinstance(
            stage.get("invalidated_reason", ""), str
        ):
            raise ManifestError(f"{name}: invalid stage metadata")
        if "legacy_status" in stage and (
            not isinstance(stage["legacy_status"], str) or stage["legacy_status"] not in STATUSES
        ):
            raise ManifestError(f"{name}: invalid legacy_status")


def validate_shape(data: object) -> None:
    """Validate the persisted shape before graph traversal or reading any artifacts."""
    if not isinstance(data, dict) or data.get("format") not in (FORMAT, LEGACY):
        raise ManifestError("unsupported or incomplete project manifest")
    project = data.get("project")
    if not isinstance(project, dict) or not isinstance(project.get("name"), str) or not project["name"]:
        raise ManifestError("project.name is required")
    legacy = data["format"] == LEGACY
    if not legacy:
        check_fields(data, ProjectManifest, "project manifest")
        check_fields(project, ProjectInfo, "project")
        if project.get("evidence_policy", "strict") not in ("strict", "trust-ai"):
            raise ManifestError("请选择 strict 或 trust-ai")
        omitted = project.get("omitted_checks", [])
        if (
            not isinstance(omitted, list)
            or not all(isinstance(item, str) for item in omitted)
            or not isinstance(project.get("version_control", {}), dict)
            or not isinstance(project.get("created_utc", ""), str)
            or not isinstance(project.get("completion_scope", ""), str)
        ):
            raise ManifestError("invalid project metadata")
        _validate_history(data.get("artifact_history", []))
        try:
            validate_project_options(project.get("run_options", {}), project.get("translation_options", {}))
        except ToolkitError as error:
            raise ManifestError(str(error)) from error
    workflow = project.get("workflow", "localization")
    if not isinstance(workflow, str) or workflow not in WORKFLOWS:
        raise ManifestError("unknown project workflow")
    artifacts, stages = data.get("artifacts"), data.get("stages")
    if not isinstance(artifacts, dict) or not isinstance(stages, dict) or not stages:
        raise ManifestError("empty or invalid stage graph")
    for name, stage in stages.items():
        if not legacy and (not isinstance(name, str) or not name):
            raise ManifestError("invalid stage name")
        _validate_stage(name, stage, legacy=legacy)
    for role, artifact in artifacts.items():
        if not legacy and (not isinstance(role, str) or not role):
            raise ManifestError("invalid artifact role")
        _validate_artifact(role, artifact, legacy=legacy)
    if legacy and set(stages) != set(DEPENDENCIES):
        raise ManifestError("legacy stage set differs")


def resolve_artifact(manifest: str | Path, stored: str) -> Path:
    return Path(stored) if Path(stored).is_absolute() else Path(manifest).parent / stored


def graph(data: ProjectManifest) -> dict[str, list[str]]:
    return DEPENDENCIES if data["format"] == LEGACY else {k: v["depends_on"] for k, v in data["stages"].items()}


def validate_graph(nodes: dict[str, list[str]]) -> None:
    _dependency_order(nodes)


def _dependency_order(nodes: dict[str, list[str]]) -> list[str]:
    visiting, done = set(), set()
    order: list[str] = []

    def visit(key: str) -> None:
        if key in visiting:
            raise ManifestError(f"dependency cycle at {key}")
        if key in done:
            return
        if key not in nodes:
            raise ManifestError(f"unknown dependency {key}")
        dependencies = nodes[key]
        if not isinstance(dependencies, list) or len(set(dependencies)) != len(dependencies):
            raise ManifestError(f"invalid dependencies for {key}")
        visiting.add(key)
        for dep in dependencies:
            visit(dep)
        visiting.remove(key)
        done.add(key)
        order.append(key)

    for key in nodes:
        visit(key)
    return order


def _remove_dependency_stage(
    dependencies: dict[str, list[str]], omitted: list[str], name: str, record: bool = True
) -> None:
    if name not in dependencies:
        return
    upstream = dependencies.pop(name)
    for key, parents in dependencies.items():
        dependencies[key] = list(
            dict.fromkeys(dep for parent in parents for dep in (upstream if parent == name else [parent]))
        )
    if record:
        omitted.append(name)


def _apply_font_dependencies(dependencies: dict[str, list[str]], selected: RunOptions, *, custom: bool) -> None:
    deployment = selected.get("font_deployment", "emulator")
    if deployment == "embedded":
        if {"font_np2", "font_dosbox_x"} & dependencies.keys():
            raise ManifestError("emulator font stages conflict with font_deployment=embedded")
        if "font_embedded" in dependencies and "font" not in dependencies["font_embedded"]:
            raise ManifestError("font_embedded requires the font stage as an input")
        if "font" in dependencies:
            dependencies.setdefault("font_embedded", ["font"])
            prerequisites: set[str] = set()

            def collect_prerequisites(stage: str) -> None:
                for parent in dependencies[stage]:
                    if parent not in prerequisites:
                        prerequisites.add(parent)
                        collect_prerequisites(parent)

            collect_prerequisites("font_embedded")
            for name in list(dependencies):
                if name != "font_embedded" and name not in prerequisites and "font" in dependencies[name]:
                    dependencies[name] = ["font_embedded" if v == "font" else v for v in dependencies[name]]
    elif custom and "font_embedded" in dependencies:
        raise ManifestError("font_embedded requires font_deployment=embedded")
    elif selected.get("build_both_emulator_fonts", False):
        if "font" not in dependencies:
            raise ManifestError("dual emulator fonts require a declared font stage")
        for stage in ("font_np2", "font_dosbox_x"):
            dependencies.setdefault(stage, ["font"])
        for name in list(dependencies):
            if name not in ("font_np2", "font_dosbox_x") and "font" in dependencies[name]:
                dependencies[name] = ["font_np2", "font_dosbox_x"] + [v for v in dependencies[name] if v != "font"]
    elif custom and {"font_np2", "font_dosbox_x"} <= dependencies.keys():
        raise ManifestError("dual emulator stages conflict with build_both_emulator_fonts=false")


def _apply_optional_asset_dependencies(
    dependencies: dict[str, list[str]], workflow: str, selected: RunOptions, omitted: list[str], *, custom: bool
) -> None:
    music = selected.get("build_music", False)
    if workflow == "music" and not music:
        raise ManifestError("music workflow requires build_music=true")
    if not music:
        _remove_dependency_stage(dependencies, omitted, "music_rebuild", record=False)
    else:
        if "baseline" not in dependencies or "release" not in dependencies:
            raise ManifestError("music construction requires baseline/release stages in a custom graph")
        dependencies.setdefault("music_rebuild", ["baseline"])
        dependencies.setdefault("audio_verify", ["music_rebuild"])
        dependencies["release"].append("audio_verify")
    if selected.get("extract_cg", False):
        if "baseline" not in dependencies or "release" not in dependencies:
            raise ManifestError("CG extraction requires baseline/release stages in a custom graph")
        dependencies.setdefault("cg_extract", ["baseline"])
        dependencies.setdefault("cg_verify", ["cg_extract"])
        dependencies["release"].append("cg_verify")
        if "image_rebuild" in dependencies and not custom:
            dependencies["image_rebuild"].append("cg_verify")
    else:
        _remove_dependency_stage(dependencies, omitted, "cg_extract", record=False)
    if selected.get("build_hdi_image", False):
        if "baseline" not in dependencies or "release" not in dependencies:
            raise ManifestError("HDI construction requires baseline/release stages")
        inputs = [
            name
            for name in (
                "parser_verify",
                "pack",
                "audio_verify",
                "cg_verify",
                "font_verify",
                "image_verify",
                "disk_verify",
            )
            if name in dependencies
        ]
        dependencies.setdefault("hdi_template", ["baseline"])
        dependencies.setdefault("hdi_build", ["hdi_template", *inputs])
        dependencies.setdefault("hdi_verify", ["hdi_build"])
        dependencies["release"].append("hdi_verify")
        if "playtest" in dependencies:
            dependencies["playtest"].append("hdi_verify")
    else:
        _remove_dependency_stage(dependencies, omitted, "hdi_build", record=False)
        _remove_dependency_stage(dependencies, omitted, "hdi_template", record=False)


def selected_dependencies(
    dependencies: dict[str, list[str]], workflow: str, options: Mapping[str, Any], custom: bool = False
) -> tuple[RunOptions, list[str]]:
    selected = cast(RunOptions, {key: options[key] for key in RUN_OPTION_KEYS if key in options})
    try:
        validate_project_options(selected, {k: options[k] for k in TRANSLATION_OPTION_KEYS if k in options})
    except ValueError as error:
        raise ManifestError(str(error)) from error
    omitted: list[str] = []
    if selected.get("skip_second_pass_and_review", False):
        _remove_dependency_stage(dependencies, omitted, "polish")
        _remove_dependency_stage(dependencies, omitted, "review")
        omitted.extend(name for name in ("polish", "review") if workflow == "localization" and name not in omitted)
    elif workflow == "localization" and not custom:
        if not options.get("require_two_pass", False):
            _remove_dependency_stage(dependencies, omitted, "polish")
        dependencies["review"] = ["polish"] if "polish" in dependencies else ["translate"]
        dependencies["font"] = ["review"]
    if workflow == "localization" and not custom:
        dependencies["translation_gaps"] = list(dependencies["font"])
        dependencies["font"] = ["translation_gaps"]
    if workflow == "images" and not custom:
        dependencies["image_verify"] = ["image_rebuild"]
        dependencies["native_verify"] = ["image_verify"]
    if not selected.get("allow_runtime_checks", True):
        _remove_dependency_stage(dependencies, omitted, "playtest")
        _remove_dependency_stage(dependencies, omitted, "native_verify")
    _apply_font_dependencies(dependencies, selected, custom=custom)
    _apply_optional_asset_dependencies(dependencies, workflow, selected, omitted, custom=custom)
    for name in dependencies:
        dependencies[name] = list(dict.fromkeys(dependencies[name]))
    return selected, omitted


def create(
    name: str,
    workflow: str = "localization",
    dependencies: dict[str, list[str]] | None = None,
    run_options: Mapping[str, Any] | None = None,
    project_root: str | Path | None = None,
    svn_repository: str | Path | None = None,
    *,
    evidence_policy: str | None = None,
) -> ProjectManifest:
    if not name:
        raise ManifestError("project.name is required")
    if workflow not in WORKFLOWS:
        raise ManifestError("unknown project workflow")
    custom = dependencies is not None
    dependencies = copy.deepcopy(dependencies if dependencies is not None else WORKFLOWS[workflow])
    if not dependencies:
        raise ManifestError("empty stage graph")
    if not all(isinstance(key, str) and key for key in dependencies):
        raise ManifestError("invalid stage name")
    validate_graph(dependencies)
    if run_options is None and "font_embedded" in dependencies:
        raise ManifestError("font_embedded requires explicit font_deployment=embedded in run_options")
    selected, omitted = (
        selected_dependencies(dependencies, workflow, run_options, custom) if run_options is not None else ({}, [])
    )
    if not dependencies:
        raise ManifestError("empty stage graph after applying options")
    validate_graph(dependencies)
    project: ProjectInfo = {"name": name, "created_utc": now(), "workflow": workflow}
    policy = (run_options or {}).get("evidence_policy", "strict") if evidence_policy is None else evidence_policy
    if policy not in ("strict", "trust-ai"):
        raise ManifestError("请选择 strict 或 trust-ai")
    project["evidence_policy"] = policy
    if run_options is not None:
        project.update({"run_options": selected, "omitted_checks": omitted, "completion_scope": "selected-stages-only"})
        project["translation_options"] = {k: run_options[k] for k in TRANSLATION_OPTION_KEYS if k in run_options}
    if run_options is not None and "enable_project_vcs" in run_options:
        if run_options["enable_project_vcs"] and project_root is None:
            raise ManifestError("enabled project VCS requires project_root")
        if project_root is not None:
            project["version_control"] = ensure_project_vcs(
                project_root,
                run_options["enable_project_vcs"],
                run_options.get("project_vcs_backend", "auto"),
                svn_repository,
            )
    return {
        "format": FORMAT,
        "project": project,
        "artifacts": {},
        "artifact_history": [],
        "stages": {
            key: {"depends_on": deps, "status": "pending", "evidence": [], "input_hashes": {}, "updated_utc": None}
            for key, deps in dependencies.items()
        },
    }


def evidence_roles(data: ProjectManifest, stage: str, evidence: Sequence[str] | None = None) -> set[str]:
    return _evidence_roles(data, graph(data), stage, evidence)


def _evidence_roles(
    data: ProjectManifest, dependencies: dict[str, list[str]], stage: str, evidence: Sequence[str] | None = None
) -> set[str]:
    roles = set(evidence if evidence is not None else data["stages"][stage]["evidence"])
    visited = set()
    pending = [stage]
    while pending:
        for dep in dependencies[pending.pop()]:
            if dep in visited:
                continue
            visited.add(dep)
            roles.update(data["stages"][dep]["evidence"])
            pending.append(dep)

    pending = list(roles)
    while pending:
        role = pending.pop()
        if role not in data["artifacts"]:
            raise ManifestError(f"unknown evidence/source role {role}")
        for dep in data["artifacts"][role]["sources"]:
            if dep not in roles:
                roles.add(dep)
                pending.append(dep)
    return roles


def current_hashes(data: ProjectManifest, manifest: str | Path) -> tuple[dict[str, str | None], list[str]]:
    actual, problems, _ = _inspect_artifacts(data, manifest)
    return actual, problems


def _inspect_artifacts(
    data: ProjectManifest, manifest: str | Path, verified: dict[Path, str] | None = None
) -> tuple[dict[str, str | None], list[str], set[str]]:
    actual: dict[str, str | None] = {}
    problems: list[str] = []
    invalid: set[str] = set()

    def problem(role: str, detail: str) -> None:
        invalid.add(role)
        problems.append(f"{role}: {detail}")

    for role, entry in data["artifacts"].items():
        try:
            path = resolve_artifact(manifest, entry["path"])
            checked = verified.get(path.resolve()) if verified else None
            measured = checked or sha256(path)
            if verified is not None:
                verified[path.resolve()] = measured
            actual[role] = measured
            if actual[role] != entry["sha256"].upper() or path.stat().st_size != entry["bytes"]:
                problem(role, "file hash/size differs")
        except OSError as error:
            actual[role] = None
            problem(role, str(error))
    if data["format"] == FORMAT:
        for role, entry in data["artifacts"].items():
            snapshots = entry["source_hashes"]
            if set(snapshots) != set(entry["sources"]):
                problem(role, "source fingerprint set differs")
            for dep, expected in snapshots.items():
                if expected is None or actual.get(dep) != expected.upper():
                    problem(role, f"source {dep} changed")
    return actual, problems, invalid


def op_gate(data: ProjectManifest, manifest: str | Path) -> GateResult:
    if data["project"].get("workflow", "localization") != "localization":
        return {"required": False, "ok": True, "status": "not-a-text-localization-workflow"}
    roles = data["artifacts"]
    if "text_manifest" not in roles or "op_static_report" not in roles:
        return {
            "required": True,
            "ok": False,
            "status": "unverified",
            "problems": ["register text_manifest and op_static_report before static completion"],
        }
    try:
        master = text_manifest.load(resolve_artifact(manifest, roles["text_manifest"]["path"]))
        path = resolve_artifact(manifest, roles["op_static_report"]["path"])
        state = op_static.validate_project_report(path, master)
        if state["ok"]:
            registered = {
                (resolve_artifact(manifest, entry["path"]).resolve(), entry["sha256"].lower())
                for entry in roles.values()
            }
            if any(
                (Path(entry["path"]).resolve(), entry["sha256"].lower()) not in registered
                for entry in state["inputs"]
                if entry["role"] == "rebuilt"
            ):
                raise ManifestError("register every rebuilt consumer stream covered by the OP report")
        return {"required": True, **state}
    except (OSError, ToolkitError, UnicodeError, json.JSONDecodeError) as error:
        return {"required": True, "ok": False, "status": "unverified", "problems": [f"{error}. Rerun audit_ops.py."]}


def verify(data: ProjectManifest, manifest: str | Path) -> ProjectReport:
    _validate(data)
    return _verify_current(data, manifest)


def _project_evidence(
    data: ProjectManifest, manifest: str | Path, *, registered: Mapping[Path, str] | None = None
) -> tuple[dict[str, str | None], list[str], set[str], GateResult]:
    ops = op_gate(data, manifest)
    verified = dict(registered or {})
    if ops["required"] and ops["ok"]:
        # Only reuse bytes actually checked in this call. The master allows draft-only edits.
        verified[Path(ops["path"])] = ops["sha256"].upper()
        for item in ops["inputs"]:
            if item["role"] in ("original", "rebuilt"):
                verified[Path(item["path"]).resolve()] = item["sha256"].upper()
    return (*_inspect_artifacts(data, manifest, verified), ops)


def _stale_stages(
    data: ProjectManifest,
    dependencies: dict[str, list[str]],
    actual: dict[str, str | None],
    invalid: set[str],
    *,
    op_failed: bool,
    manifest: str | Path,
) -> dict[str, str]:
    stale: dict[str, str] = {}
    for name, parents in dependencies.items():
        stage = data["stages"][name]
        if stage["status"] == "stale":
            stale[name] = stage.get("invalidated_reason", "stale evidence")
        if stage["status"] == "complete":
            if not stage["evidence"]:
                stale[name] = "complete without evidence"
            for dep in parents:
                if data["stages"][dep]["status"] != "complete":
                    stale[name] = f"dependency {dep} incomplete"
            try:
                roles = _evidence_roles(data, dependencies, name)
                if data["format"] == FORMAT:
                    snapshot = stage["input_hashes"]
                    if snapshot.keys() != roles or any(
                        value is None or actual[role] != value.upper() for role, value in snapshot.items()
                    ):
                        stale[name] = "input/evidence fingerprints changed or missing"
                    if roles & invalid:
                        stale[name] = "completion evidence or source lineage is invalid"
            except ManifestError as error:
                stale[name] = str(error)
    if op_failed:
        for name in ("pack", "parser_verify", "op_verify", "release"):
            if name in data["stages"] and data["stages"][name]["status"] == "complete":
                stale.setdefault(name, "OP static evidence missing, failed or stale")
    if data["format"] == FORMAT and data["project"].get("evidence_policy", "strict") == "strict":
        checks = StageChecks(data, Path(manifest))
        for name, stage in data["stages"].items():
            if stage["status"] == "complete" and name not in stale:
                issue = checks.problem(name, stage["evidence"])
                if issue:
                    stale[name] = issue
    _propagate_stale(data, dependencies, stale)
    return stale


def _propagate_stale(data: ProjectManifest, dependencies: dict[str, list[str]], stale: dict[str, str]) -> None:
    changed = True
    while changed:
        changed = False
        for name, deps in dependencies.items():
            if (
                name not in stale
                and any(dep in stale for dep in deps)
                and data["stages"][name]["status"] in ("complete", "in_progress")
            ):
                stale[name] = "upstream dependency has invalid evidence"
                changed = True


def _verify_current(data: ProjectManifest, manifest: str | Path) -> ProjectReport:
    actual, problems, invalid, ops = _project_evidence(data, manifest)
    stale = _stale_stages(data, graph(data), actual, invalid, op_failed=not ops["ok"], manifest=manifest)
    complete = all(v["status"] == "complete" for v in data["stages"].values())
    policy = data["project"].get("evidence_policy", "strict") if data["format"] == FORMAT else "legacy"
    return {
        "format": data["format"],
        "artifacts": len(data["artifacts"]),
        "stages": len(data["stages"]),
        "problems": problems,
        "stale_stages": stale,
        "ok": not problems and not stale and (not complete or ops["ok"]),
        "ready": not problems and not stale and complete and ops["ok"],
        "op_static": ops,
        "omitted_checks": data["project"].get("omitted_checks", []),
        "evidence_policy": policy,
        "stage_checks_skipped": list(data["stages"]) if policy != "strict" else [],
    }


def invalidate(data: ProjectManifest, manifest: str | Path) -> None:
    _mark_stale(data, _verify_current(data, manifest)["stale_stages"])


def _mark_stale(data: ProjectManifest, stale: dict[str, str]) -> None:
    for name, reason in stale.items():
        stage = data["stages"][name]
        stage.update({"status": "stale", "invalidated_reason": reason, "updated_utc": now()})


_FileStamp = tuple[Path, int, int, int, int, int]


def _file_stamp(path: Path) -> _FileStamp:
    info = path.stat()
    return (path.resolve(), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _unchanged(stamps: Mapping[Path, _FileStamp]) -> None:
    for path, prior in stamps.items():
        if prior != _file_stamp(path):
            raise ManifestError(f"artifact changed during registration: {path}")


def _parse_batch_records(
    data: ProjectManifest, records: Sequence[Mapping[str, Any]], base: Path
) -> tuple[dict[str, Path], dict[str, list[str]]]:
    if not isinstance(records, (list, tuple)) or not records:
        raise ManifestError("expected a non-empty artifact array")
    edits: dict[str, Path] = {}
    dependencies = {k: v["sources"] for k, v in data["artifacts"].items()}
    for row in records:
        if not isinstance(row, Mapping) or set(row) - {"role", "path", "sources"}:
            raise ManifestError("invalid artifact fields")
        role, name, sources = row.get("role"), row.get("path"), row.get("sources", [])
        if not isinstance(role, str) or not role.strip() or role in edits:
            raise ManifestError("empty or duplicate artifact role")
        if not isinstance(name, (str, Path)) or not name or not _strings(sources):
            raise ManifestError("expected an artifact path and distinct source roles")
        edits[role] = base / name
        dependencies[role] = list(sources)
    return edits, dependencies


def _batch_candidate(
    data: ProjectManifest,
    manifest: Path,
    records: Sequence[Mapping[str, Any]],
    base: Path,
) -> tuple[ProjectManifest, dict[Path, _FileStamp]]:
    """Apply edits to an isolated candidate. Reuse hashes only for this transaction."""
    edits, dependencies = _parse_batch_records(data, records, base)
    order = _dependency_order(dependencies)
    candidate = copy.deepcopy(data)
    artifacts = candidate["artifacts"]
    stamps: dict[Path, _FileStamp] = {}
    hashes: dict[Path, str] = {}
    updated = now()
    for role in order:
        if role not in edits:
            continue
        path = edits[role]
        if not path.is_file() or path.resolve() == manifest.resolve():
            raise ManifestError(f"artifact does not exist or is the manifest: {path}")
        stamp = _file_stamp(path)
        source = stamp[0]
        if source not in hashes:
            hashes[source] = sha256(source)
        stamps.setdefault(path, stamp)
        try:
            stored = source.relative_to(manifest.parent.resolve()).as_posix()
        except ValueError:
            stored = str(source)
        prior = artifacts.get(role)
        entry: Artifact = {
            "path": stored,
            "bytes": stamp[3],
            "sha256": hashes[source],
            "sources": dependencies[role],
            "source_hashes": {r: artifacts[r]["sha256"].upper() for r in dependencies[role]},
            "registered_utc": updated,
        }
        if prior:
            if {**prior, "registered_utc": updated} == entry:
                continue
            candidate.setdefault("artifact_history", []).append({"role": role, "entry": prior})
        artifacts[role] = entry

    # Guard existing parents as well. An unrelated missing artifact should mark
    # its own stages stale without preventing independent work.
    for role, entry in artifacts.items():
        if role not in edits:
            path = resolve_artifact(manifest, entry["path"])
            if path.is_file():
                stamps.setdefault(path, _file_stamp(path))
    actual, _, invalid, ops = _project_evidence(candidate, manifest, registered=hashes)
    for role in order:
        for parent in dependencies[role]:
            if parent in invalid:
                invalid.add(role)
                if role in edits:
                    raise ManifestError(f"source {parent} is stale")
        if role in edits and role in invalid:
            raise ManifestError(f"artifact {role} changed during registration")
    stale = _stale_stages(candidate, graph(candidate), actual, invalid, op_failed=not ops["ok"], manifest=manifest)
    _mark_stale(candidate, stale)
    return candidate, stamps


def add_artifacts(data: ProjectManifest, manifest: str | Path, records: Sequence[Mapping[str, Any]]) -> None:
    """Register a batch atomically in memory, with paths relative to the process directory."""
    candidate, stamps = _batch_candidate(data, Path(manifest), records, Path.cwd())
    _unchanged(stamps)
    data.update(candidate)


def add_artifact(
    data: ProjectManifest, manifest: str | Path, role: str, path: str | Path, sources: Sequence[str] = ()
) -> None:
    if len(set(sources)) != len(sources) or any(x not in data["artifacts"] for x in sources):
        raise ManifestError("duplicate/unknown source role")
    add_artifacts(data, manifest, [{"role": role, "path": path, "sources": list(sources)}])


def set_stage(
    data: ProjectManifest, manifest: str | Path, name: str, status: StageStatus, evidence: Sequence[str]
) -> None:
    if name not in data["stages"] or status not in STATUSES:
        raise ManifestError("unknown stage/status")
    if len(evidence) != len(set(evidence)) or any(r not in data["artifacts"] for r in evidence):
        raise ManifestError("duplicate/unknown evidence")
    if status == "complete" and not evidence:
        raise ManifestError("complete requires evidence")
    dependencies = graph(data)
    roles = _evidence_roles(data, dependencies, name, evidence)
    actual, _, invalid, ops = _project_evidence(data, manifest)
    stage = data["stages"][name].copy()
    stage.update(
        {
            "status": status,
            "evidence": list(evidence),
            "input_hashes": {r: actual[r] for r in roles},
            "updated_utc": now(),
        }
    )
    stage.pop("invalidated_reason", None)
    candidate: ProjectManifest = {**data, "stages": {**data["stages"], name: stage}}
    stale = _stale_stages(candidate, dependencies, actual, invalid, op_failed=not ops["ok"], manifest=manifest)
    if status == "complete" and name in stale:
        raise ManifestError(f"{name}: {stale[name]}")
    data["stages"][name] = stage
    _mark_stale(data, stale)


def migrate(data: ProjectManifest, manifest: str | Path) -> ProjectManifest:
    if data["format"] != LEGACY:
        raise ManifestError("migration requires v1")
    _validate(data)
    actual, problems, invalid = _inspect_artifacts(data, manifest)
    # v1 has no OP gate. Historical completions are invalidated below, never approved.
    stale = _stale_stages(data, DEPENDENCIES, actual, invalid, op_failed=False, manifest=manifest)
    if problems or stale:
        raise ManifestError(f"legacy integrity failed: {problems}, {stale}")
    result = copy.deepcopy(data)
    result["format"] = FORMAT
    result["artifact_history"] = []
    for entry in result["artifacts"].values():
        entry["path"] = str(resolve_artifact(manifest, entry["path"]).resolve())
        entry["source_hashes"] = {r: result["artifacts"][r]["sha256"].upper() for r in entry["sources"]}
    for name, stage in result["stages"].items():
        stage["depends_on"] = DEPENDENCIES[name]
        stage["input_hashes"] = {}
        if stage["status"] == "complete":
            stage.update(
                {
                    "legacy_status": "complete",
                    "status": "stale",
                    "invalidated_reason": "v1 has no historical input snapshots",
                }
            )
    validate_shape(result)
    return result


def main() -> int:
    p = ConfiguredParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    q = sub.add_parser("init")
    q.add_argument("--manifest", type=Path, required=True)
    q.add_argument("--name", required=True)
    q.add_argument("--workflow", choices=WORKFLOWS, default="localization")
    q.add_argument("--stages-file", type=Path)
    q.add_argument(
        "--evidence-policy", choices=("strict", "trust-ai"), help="strict 逐阶段核验证据，trust-ai 只执行原有检查"
    )
    q.add_argument("--force", action="store_true")
    q.add_argument("--project-root", type=Path)
    q.add_argument("--svn-repository", type=Path)
    q = sub.add_parser("add-artifact")
    q.add_argument("--manifest", type=Path, required=True)
    q.add_argument("--role", required=True)
    q.add_argument("--path", type=Path, required=True)
    q.add_argument("--source", action="append", default=[])
    q = sub.add_parser("add-artifacts", help="Register a batch of files and dependencies in one transaction")
    q.add_argument("--manifest", type=Path, required=True)
    q.add_argument("--batch", type=Path, required=True, help="JSON with artifacts; paths relative to its directory")
    q = sub.add_parser("set-stage")
    q.add_argument("--manifest", type=Path, required=True)
    q.add_argument("--stage", required=True)
    q.add_argument("--status", choices=sorted(STATUSES), required=True)
    q.add_argument("--evidence", action="append", default=[])
    q = sub.add_parser("verify")
    q.add_argument("--manifest", type=Path, required=True)
    q.add_argument("--require-complete", action=argparse.BooleanOptionalAction)
    q.add_argument("--report", type=Path, help="Write verification results to a new, separate file")
    report_logs.add_log_options(q)
    q = sub.add_parser("migrate")
    q.add_argument("--manifest", type=Path, required=True)
    q.add_argument("--out", type=Path, required=True)
    a = configured_args(p, "build-pc98-release", "project_manifest.py")
    try:
        if a.command == "init":
            if a.manifest.exists() and not a.force:
                raise FileExistsError("project manifest exists; use --force to reset it")
            dependencies = read_json(a.stages_file) if a.stages_file else None
            data = create(
                a.name,
                a.workflow,
                dependencies,
                a.pc98_options or None,
                a.project_root or a.manifest.parent,
                a.svn_repository,
                evidence_policy=a.evidence_policy,
            )
            atomic_json(a.manifest, data, overwrite=a.force)
        else:
            data, revision = _read_revision(a.manifest)
            if a.command == "verify":
                report_logs.preflight(a, *([a.report] if a.report else []))
                result = _verify_current(data, a.manifest)
                if a.report:
                    inputs = [
                        a.manifest,
                        *(resolve_artifact(a.manifest, e["path"]) for e in data["artifacts"].values()),
                    ]
                    if any(a.report.resolve() == path.resolve() for path in inputs):
                        raise ManifestError("report overlaps manifest or artifact")
                    atomic_json(a.report, result, overwrite=False)
                if a.log_dir or a.summary:
                    report_logs.emit(result, a, a.report)
                else:
                    print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0 if result["ok"] and (not a.require_complete or result["ready"]) else 1
            if a.command == "migrate":
                if a.out.resolve() == a.manifest.resolve():
                    raise ManifestError("migration output must differ from v1 input")
                atomic_json(a.out, migrate(data, a.manifest))
                return 0
            if data["format"] != FORMAT:
                raise ManifestError("migrate v1 before modifying it")
            if a.command == "add-artifacts":
                batch_stamp = _file_stamp(a.batch)
                batch = read_json(a.batch)
                if not isinstance(batch, dict) or set(batch) != {"artifacts"}:
                    raise ManifestError("expected a batch object with artifacts")
                candidate, stamps = _batch_candidate(data, a.manifest, batch["artifacts"], a.batch.parent)
                stamps[a.batch] = batch_stamp
                atomic_json(a.manifest, candidate, expected=revision, before_replace=lambda: _unchanged(stamps))
                print("project manifest updated")
                return 0
            if a.command == "add-artifact":
                add_artifact(data, a.manifest, a.role, a.path, a.source)
            else:
                set_stage(data, a.manifest, a.stage, a.status, a.evidence)
            atomic_json(a.manifest, data, expected=revision)
        print("project manifest updated")
        return 0
    except CLI_ERRORS as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
