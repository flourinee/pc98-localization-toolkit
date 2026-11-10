#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Resolve execution contracts; optional receipts pin explicitly recorded choices."""
from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path
import sys
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .contracts import TranslationContract

from .io import read_json as read_json, fingerprint as fingerprint, digest as digest

SKILLS = Path(__file__).resolve().parents[2]
CONFIG_FORMAT = "pc98-skill-options-v1"
PROJECT_FORMAT = "pc98-project-options-v1"
RECEIPT_FORMAT = "pc98-options-confirmation-v1"
PROJECT_VCS_STATE = ".pc98-vcs.json"


def project_vcs_enabled(path):
    """A project-local state marker also applies to legacy file-writing callers."""
    for parent in Path(path).resolve().parents:
        marker = parent / PROJECT_VCS_STATE
        if marker.exists():
            state = read_json(marker)
            if state.get("format") != "pc98-project-vcs-v1" or type(state.get("enabled")) is not bool:
                raise ValueError("invalid project version-control state marker")
            return state["enabled"]
    return False
RUN_OPTION_KEYS = (
    "build_both_emulator_fonts", "translation_subagents", "skip_second_pass_and_review",
    "allow_runtime_checks", "build_music", "extract_cg", "build_hdi_image", "enable_project_vcs",
    "font_deployment",
)
FONT_DEPLOYMENTS = ("emulator", "embedded")
TRANSLATION_OPTION_KEYS = (
    "translation_backend", "target_language", "local_api_base", "local_model", "local_api_key_env",
    "local_temperature", "local_max_tokens", "local_timeout_seconds", "local_retries", "local_batch_items",
    "local_max_input_chars", "local_max_response_bytes", "local_json_mode", "gap_include_suspects", "gap_target_field", "gap_project_name", "text_csv_layout",
    "require_two_pass", "require_independent_review", "require_full_read",
    "allow_localized_adaptation",
)
REVIEW_REQUIREMENTS = ("require_two_pass", "require_independent_review", "require_full_read")
LOCALIZED_ADAPTATION_QUESTION = (
    "是否允许在准确反映原意、保持翻译忠实可靠的基础上，为本地化调整文本出现顺序、语序，"
    "补充符合语境的俚语、短注释等，并相应调整控制符，即使原文与译文不再逐条对应？"
)


def translation_contract(values: Mapping[str, Any]) -> TranslationContract:
    """Describe a resolved policy; None means a developer choice is still needed."""
    choice: bool | None = values.get("allow_localized_adaptation")
    return {
        "text_control_separation": "required",
        "control_merge": "project-adapter-at-build",
        "allow_localized_adaptation": choice,
        "developer_choice_required": choice is None,
        "developer_question": LOCALIZED_ADAPTATION_QUESTION,
        "source_correspondence": "pending" if choice is None else "explicit-mapping" if choice else "source-units",
        "structural_changes": "project-adapter-only",
    }


def validate_review_options(values):
    """Check an explicitly selected review policy at configuration/API boundaries."""
    for key in REVIEW_REQUIREMENTS:
        if key in values and type(values[key]) is not bool:
            raise ValueError(f"{key}: expected boolean")
    if values.get("skip_second_pass_and_review", False) and any(values.get(key, False) for key in REVIEW_REQUIREMENTS):
        raise ValueError("skip_second_pass_and_review conflicts with required review methods")


def validate_run_options(values):
    """The legacy switches remain booleans; font deployment is an enum."""
    if not isinstance(values, dict) or set(values) - set(RUN_OPTION_KEYS):
        raise ValueError("run_options contains unknown settings")
    for key, value in values.items():
        if key == "font_deployment":
            if not isinstance(value, str) or value not in FONT_DEPLOYMENTS:
                raise ValueError("font_deployment must be emulator or embedded")
        elif type(value) is not bool:
            raise ValueError(f"{key}: expected boolean")
    if values.get("font_deployment", "emulator") == "embedded" and values.get("build_both_emulator_fonts", False):
        raise ValueError("font_deployment=embedded conflicts with build_both_emulator_fonts=true; build the two deployment modes separately")


def action_problem(entry, action):
    values = entry["options"]
    if action == "runtime-check":
        return None if values.get("allow_runtime_checks", True) else "allow_runtime_checks=false"
    if action not in values["actions"]:
        return f"action is not enabled: {action}"
    if action in ("probe", "route") and not values.get("allow_runtime_checks", True):
        return "allow_runtime_checks=false"
    if entry["skill"] == "translate-pc98-text" and action in ("polish", "review") and values.get("skip_second_pass_and_review", False):
        return "skip_second_pass_and_review=true"
    if entry["skill"] == "translate-pc98-text" and action in ("draft", "polish") and values.get("allow_localized_adaptation") is None:
        return "allow_localized_adaptation is unresolved; ask the developer before translation"
    if entry["skill"] == "rebuild-pc98-music" and action == "reconstruct" and not values.get("build_music", False):
        return "build_music=false"
    if entry["skill"] == "rebuild-pc98-images" and action == "export" and not values.get("extract_cg", False):
        return "extract_cg=false"
    return None


def execution_plan(entry):
    values = entry["options"]
    blocked = {action: problem for action in values["actions"] if (problem := action_problem(entry, action))}
    plan = {"enabled_actions": [a for a in values["actions"] if a not in blocked], "disabled_actions": blocked}
    if "allow_localized_adaptation" in values:
        plan["translation_contract"] = translation_contract(values)
    deployment = values.get("font_deployment", "emulator")
    if "font_deployment" in values:
        plan["font_deployment"] = deployment
    if "build_both_emulator_fonts" in values:
        plan["emulator_font_targets"] = ([] if deployment == "embedded" else
                                         ["np2", "dosbox-x"] if values["build_both_emulator_fonts"] else ["project-selected-target"])
    if "translation_subagents" in values:
        actor = "agent-selected" if values["translation_subagents"] else "main-agent"
        backend = values.get("translation_backend", "agent")
        skip = values["skip_second_pass_and_review"]
        plan["translation"] = {"draft": "local-model" if backend == "local-openai" else actor, "draft_coordinator": actor,
                               "backend": backend, "second_pass": "skipped" if skip else "required" if values.get("require_two_pass", False) else "agent-selected",
                               "review": "skipped" if skip else "independent-review" if values.get("require_independent_review", False) else actor,
                               "review_required": not skip, "subagents_allowed": values["translation_subagents"],
                               **{key: values.get(key, False) for key in REVIEW_REQUIREMENTS}}
    if "allow_runtime_checks" in values:
        plan["runtime_checks"] = "allowed" if values["allow_runtime_checks"] else "skipped-by-request"
        plan["static_checks"] = "required"
    if "build_hdi_image" in values:
        plan["hdi_image"] = "build-and-verify" if values["build_hdi_image"] else "not-requested"
    if "enable_project_vcs" in values:
        plan["project_version_control"] = {"enabled": values["enable_project_vcs"],
            "backend": values.get("project_vcs_backend", "project-selected"),
            "file_history": "git-or-svn-only" if values["enable_project_vcs"] else "project-policy"}
    return plan




def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def catalog(skill, skills_root=SKILLS):
    if not isinstance(skill, str) or not skill or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in skill):
        raise ValueError("invalid skill name")
    data = read_json(Path(skills_root) / skill / "config" / "options.json")
    if data.get("format") != "pc98-option-catalog-v1" or data.get("skill") != skill:
        raise ValueError("invalid option catalog")
    return data


def validate_value(key, value, spec):
    if value is None and spec.get("nullable"):
        return
    kind = spec["type"]
    valid = {"boolean": type(value) is bool, "integer": type(value) is int,
             "number": type(value) in (int, float), "string": isinstance(value, str),
             "strings": isinstance(value, list) and all(isinstance(v, str) for v in value)}.get(kind, False)
    if not valid:
        raise ValueError(f"{key}: expected {kind}")
    if kind in ("integer", "number"):
        if (type(value) is float and not math.isfinite(value)) or value < spec.get("minimum", -math.inf) or value > spec.get("maximum", math.inf):
            raise ValueError(f"{key}: outside allowed range")
    values = value if kind == "strings" else [value]
    if kind == "strings" and len(value) != len(set(value)):
        raise ValueError(f"{key}: duplicate values")
    if "choices" in spec and any(v not in spec["choices"] for v in values):
        raise ValueError(f"{key}: allowed values are {spec['choices']}")
    if kind in ("string", "strings") and any(not v or any(c in v for c in "\r\n\0") for v in values):
        raise ValueError(f"{key}: expected nonempty single-line values")


def resolve_one(path, skills_root=SKILLS, project_options=None):
    """Parse one external configuration into its complete effective options."""
    path = Path(path).resolve()
    return _resolve_one(path, read_json(path), skills_root, project_options)


def _resolve_one(path, raw, skills_root, project_options=None):
    if not isinstance(raw, dict) or raw.get("format") != CONFIG_FORMAT or set(raw) - {"format", "skill", "options", "context"}:
        raise ValueError("expected pc98-skill-options-v1 with format/skill/options/context only")
    spec = catalog(raw["skill"], skills_root)
    supplied = raw.get("options", {})
    context = raw.get("context", {})
    if not isinstance(supplied, dict) or not isinstance(context, dict):
        raise ValueError("options and context must be objects")
    if set(supplied) - set(spec["options"]):
        raise ValueError(f"unknown options: {sorted(set(supplied) - set(spec['options']))}")
    if set(context) - set(spec.get("context", {})):
        raise ValueError(f"unknown context: {sorted(set(context) - set(spec.get('context', {})))}")
    project_options = {k: v for k, v in (project_options or {}).items() if k in spec["options"]}
    effective = {}
    files = {}
    for key, definition in spec["options"].items():
        value = copy.deepcopy(project_options.get(key, supplied.get(key, definition["default"])))
        validate_value(key, value, definition)
        if definition.get("path") and value is not None:
            value = [str((path.parent / v).resolve()) for v in value] if isinstance(value, list) else str((path.parent / value).resolve())
        effective[key] = value
    validate_run_options({key: value for key, value in effective.items() if key in RUN_OPTION_KEYS})
    validate_review_options(effective)
    for key, value in context.items():
        if not isinstance(value, str) or not value:
            raise ValueError(f"context.{key} requires a file path")
        source = (path.parent / value).resolve()
        content = source.read_bytes()
        files[key] = {"path": str(source), "sha256": digest(content)}
        if spec["context"][key].get("json"):
            files[key]["settings"] = read_json(source)
    result = {"skill": raw["skill"], "catalog_sha256": fingerprint(spec), "options": effective, "context": files}
    if project_options:
        result["project_overrides"] = project_options
    result["execution_plan"] = execution_plan(result)
    return {**result, "fingerprint": fingerprint(result)}


def resolve(path, skills_root=SKILLS, selected=None):
    path = Path(path).resolve()
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise ValueError("config must be a JSON object")
    if raw.get("format") == CONFIG_FORMAT:
        one = _resolve_one(path, raw, skills_root)
        if selected and set(selected) != {one["skill"]}:
            raise ValueError("skill is absent from config")
        return {one["skill"]: one}
    if raw.get("format") != PROJECT_FORMAT or set(raw) - {"format", "skills", "run_options", "translation_options"} or not isinstance(raw.get("skills"), dict) or not raw["skills"]:
        raise ValueError("expected a skill config or nonempty pc98-project-options-v1")
    run_options = raw.get("run_options", {})
    validate_run_options(run_options)
    translation_options = raw.get("translation_options", {})
    if not isinstance(translation_options, dict) or set(translation_options) - set(TRANSLATION_OPTION_KEYS):
        raise ValueError("translation_options contains unknown settings")
    project_options = {**run_options, **translation_options}
    entries = {}
    if selected and not set(selected) <= set(raw["skills"]):
        raise ValueError("skill is absent from project config")
    for skill, filename in raw["skills"].items():
        if selected and skill not in selected:
            continue
        if not isinstance(filename, str) or not filename:
            raise ValueError("project skill config must be a file path")
        one = resolve_one(path.parent / filename, skills_root, project_options)
        if one["skill"] != skill:
            raise ValueError(f"project key and skill config disagree: {skill}")
        entries[skill] = one
    return entries


def verify_confirmation(entries, receipt_path, selected=None):
    receipt = read_json(receipt_path)
    if receipt.get("format") != RECEIPT_FORMAT or not isinstance(receipt.get("decision"), str) or not receipt["decision"].strip():
        raise ValueError("invalid confirmation record")
    names = selected or list(entries)
    for skill in names:
        saved = receipt.get("skills", {}).get(skill)
        if skill not in entries or saved != entries[skill]:
            raise ValueError(f"unconfirmed or changed options/context: {skill}; show changes and record the user's new choices")
    return receipt


def inherit(entries, receipt_path, skill, shared, skills_root=SKILLS):
    """Hand off resolved entries. Pass None for a handoff without a receipt."""
    receipt = verify_confirmation(entries, receipt_path, [skill]) if receipt_path is not None else None
    spec = catalog(skill, skills_root)
    if shared not in spec.get("shared", {}):
        raise ValueError(f"{skill} does not hand off options to {shared}")
    entry = entries[skill]
    return {"format": "pc98-shared-options-v1", "from_skill": skill, "to_skill": shared,
            "fingerprint": entry["fingerprint"], "options": {k: entry["options"][k] for k in spec["shared"][shared]},
            "context": entry["context"], **({"decision": receipt["decision"]} if receipt is not None else {})}


def _parsers(parser):
    yield parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for sub in action.choices.values():
                yield from _parsers(sub)


def configured_args(parser, skill, script, argv=None, skills_root=SKILLS):
    """Resolve a CLI invocation; verify a choice record only when supplied.

    CLI arguments identifying input/output artifacts still belong to each tool.
    Bound options may be repeated on the CLI only with the configured value.
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
    meta = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    meta.add_argument("--config", type=Path)
    meta.add_argument("--confirmation", type=Path)
    meta.add_argument("--show-options", action="store_true")
    config, remaining = meta.parse_known_args(arguments)
    parser.epilog = (parser.epilog or "") + " Configured runs: --config FILE [--confirmation FILE]; --show-options previews without executing."
    if not config.config:
        if config.confirmation or config.show_options:
            parser.error("--confirmation/--show-options require --config")
        result = parser.parse_args(remaining)
        result.pc98_options = {}
        result.pc98_context = {}
        return result
    if "--help" in remaining or "-h" in remaining:
        return parser.parse_args(remaining)
    try:
        entries = resolve(config.config, skills_root, [skill])
        if skill not in entries:
            raise ValueError(f"config does not include {skill}")
        entry = entries[skill]
        spec = catalog(skill, skills_root)
        # Determine the subcommand before applying defaults; required artifact
        # arguments are parsed only once after the defaults have been installed.
        command = remaining[0] if remaining and f"{script}:{remaining[0]}" in spec["tools"] else None
        tool = spec["tools"].get(f"{script}:{command}", spec["tools"].get(script))
        if tool is None:
            raise ValueError(f"no configured interface for {script}; use a documented tool/subcommand")
        bindings = tool.get("arguments", {})
        for sub in _parsers(parser):
            for action in sub._actions:
                if action.dest in bindings:
                    value = entry["options"][bindings[action.dest]]
                    # argparse applies type conversion to string defaults only.
                    if value is not None and action.type and isinstance(value, (str, list)):
                        value = [action.type(v) for v in value] if isinstance(value, list) else action.type(value)
                    action.default = copy.deepcopy(value)
                    if value is not None:
                        action.required = False
                    sub._defaults.pop(action.dest, None)
        result = parser.parse_args(remaining)
        for dest, key in bindings.items():
            value = getattr(result, dest)
            normalized = [str(v) if isinstance(v, Path) else v for v in value] if isinstance(value, list) else str(value) if isinstance(value, Path) else value
            if normalized != entry["options"][key]:
                raise ValueError(f"CLI {dest} differs from configured {key}; update the config")
        for dest, context_key in tool.get("context", {}).items():
            value = getattr(result, dest, None)
            if value is not None:
                expected = entry["context"].get(context_key)
                if not expected or Path(value).resolve() != Path(expected["path"]):
                    raise ValueError(f"declare the exact --{dest.replace('_', '-')} file in context.{context_key}")
        action = tool.get("action")
        if "action_by_flag" in tool:
            flag = tool["action_by_flag"]
            action = flag["true"] if getattr(result, flag["argument"]) else flag["false"]
        if script == "package_gpl_release.py" and not getattr(result, "release_root", None):
            source_mode = entry["options"]["font_sources"]
            if source_mode == "none" or (source_mode == "profile") != bool(result.profile):
                raise ValueError("font_sources must match this source-package operation (wqy or profile)")
        if config.show_options:
            print(json.dumps({"effective": entry, "tool": script, "action": action, "execution": False}, ensure_ascii=False, indent=2))
            raise SystemExit(0)
        if action and (problem := action_problem(entry, action)):
            raise ValueError(problem)
        if config.confirmation:
            verify_confirmation(entries, config.confirmation, [skill])
        result.pc98_options = entry["options"]
        result.pc98_context = entry["context"]
        return result
    except Exception as error:
        parser.error(str(error))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="copy independent skill configs into a fresh project folder")
    init.add_argument("--out-dir", type=Path, required=True)
    init.add_argument("--skill", action="append")
    for command in ("show", "confirm", "verify", "inherit", "check-action"):
        child = sub.add_parser(command)
        child.add_argument("--config", type=Path, required=True)
        child.add_argument("--skill")
        if command != "show":
            child.add_argument("--confirmation", type=Path, required=command in ("confirm", "verify"))
        if command == "confirm":
            child.add_argument("--decision", required=True, help="reference/quote of the user's actual choices; not an authorization token")
        if command == "inherit":
            child.add_argument("--shared", required=True)
        if command == "check-action":
            child.add_argument("--action", required=True)
    args = parser.parse_args()
    try:
        if args.command == "init":
            names = args.skill or sorted(p.parent.parent.name for p in SKILLS.glob("*/config/defaults.json"))
            if len(names) != len(set(names)):
                raise ValueError("duplicate skill selection")
            configs = {name: read_json(SKILLS / name / "config" / "defaults.json") for name in names if catalog(name)}
            if args.out_dir.exists():
                raise FileExistsError("use a fresh options directory")
            for name, data in configs.items():
                write_new(args.out_dir / (name + ".json"), data)
            run_options = {}
            translation_options = {}
            for data in configs.values():
                for key in RUN_OPTION_KEYS:
                    if key in data["options"]:
                        run_options[key] = data["options"][key]
                for key in TRANSLATION_OPTION_KEYS:
                    if key in data["options"]:
                        translation_options[key] = data["options"][key]
            write_new(args.out_dir / "project.json", {"format": PROJECT_FORMAT, "run_options": run_options,
                      "translation_options": translation_options, "skills": {name: name + ".json" for name in names}})
            result = {"configs": names, "project": str(args.out_dir / "project.json"), "confirmed": False}
        else:
            entries = resolve(args.config, selected=[args.skill] if args.skill else None)
            if args.skill:
                if args.skill not in entries:
                    raise ValueError("skill is absent from project config")
                entries = {args.skill: entries[args.skill]}
            if args.command == "show":
                result = {"skills": entries, "confirmed": False}
            elif args.command == "confirm":
                if not args.decision.strip():
                    raise ValueError("record the actual user choice or prior session instruction")
                result = {"format": RECEIPT_FORMAT, "decision": args.decision.strip(), "skills": entries}
                write_new(args.confirmation, result)
            elif args.command == "inherit":
                if len(entries) != 1:
                    raise ValueError("inherit requires --skill when config contains multiple skills")
                result = inherit(entries, args.confirmation, next(iter(entries)), args.shared)
            elif args.command == "check-action":
                if len(entries) != 1:
                    raise ValueError("check-action requires --skill when config contains multiple skills")
                if args.confirmation:
                    verify_confirmation(entries, args.confirmation)
                entry = next(iter(entries.values()))
                if problem := action_problem(entry, args.action):
                    raise ValueError(problem)
                result = {"ok": True, "skill": entry["skill"], "action": args.action, "execution": False}
            else:
                verify_confirmation(entries, args.confirmation)
                result = {"ok": True, "skills": list(entries)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
