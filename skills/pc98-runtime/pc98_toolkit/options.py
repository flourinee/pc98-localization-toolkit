#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Resolve skill/project configurations and bind CLI defaults."""
from __future__ import annotations
from collections.abc import Iterator

import argparse
from collections.abc import Mapping, Sequence
import copy
import json
import math
from pathlib import Path
import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .contracts import TranslationContract

from .errors import ToolkitError
from .io import CLI_ERRORS, atomic_json, digest as digest, fingerprint as fingerprint, read_json as read_json

_PACKAGE = Path(__file__).resolve().parent
SKILLS = _PACKAGE.parent if (_PACKAGE.parent / "build-pc98-fonts").is_dir() else _PACKAGE.parents[1]
CONFIG_FORMAT = "pc98-skill-options-v1"
PROJECT_FORMAT = "pc98-project-options-v1"
PROJECT_VCS_STATE = ".pc98-vcs.json"

RUN_OPTION_KEYS = (
    "build_both_emulator_fonts", "translation_subagents", "skip_second_pass_and_review",
    "allow_runtime_checks", "build_music", "extract_cg", "build_hdi_image", "enable_project_vcs",
    "font_deployment",
)
FONT_DEPLOYMENTS = ("emulator", "embedded")
TRANSLATION_OPTION_KEYS = (
    "translation_backend", "target_language", "local_api_base", "local_model", "local_api_key_env",
    "local_temperature", "local_max_tokens", "local_timeout_seconds", "local_retries", "local_batch_items",
    "local_context_mode", "local_window_before", "local_window_after",
    "local_max_input_chars", "local_max_response_bytes", "local_json_mode", "gap_include_suspects",
    "gap_target_field", "gap_project_name", "text_csv_layout",
    "require_two_pass", "require_independent_review", "require_full_read",
    "allow_localized_adaptation",
)
REVIEW_REQUIREMENTS = ("require_two_pass", "require_independent_review", "require_full_read")
LOCALIZED_ADAPTATION_QUESTION = (
    "是否允许在准确反映原意、保持翻译忠实可靠的基础上，为本地化调整文本出现顺序、语序，"
    "补充符合语境的俚语、短注释等，并相应调整控制符，即使原文与译文不再逐条对应？"
)


def project_vcs_enabled(path: str | Path) -> bool:
    for parent in Path(path).resolve().parents:
        marker = parent / PROJECT_VCS_STATE
        if marker.is_file():
            state = read_json(marker)
            if state.get("format") != "pc98-project-vcs-v1":
                raise ToolkitError("invalid project version-control state marker")
            return bool(state.get("enabled"))
    return False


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


def validate_review_options(values: Mapping[str, Any]) -> None:
    for key in REVIEW_REQUIREMENTS:
        if key in values and not isinstance(values[key], bool):
            raise ToolkitError(f"{key}: expected boolean")
    if values.get("skip_second_pass_and_review", False) and any(values.get(key, False) for key in REVIEW_REQUIREMENTS):
        raise ToolkitError("skip_second_pass_and_review conflicts with required review methods")


def validate_run_options(values: object) -> None:
    if not isinstance(values, dict) or set(values) - set(RUN_OPTION_KEYS):
        raise ToolkitError("run_options contains unknown settings")
    for key, value in values.items():
        if key == "font_deployment":
            if value not in FONT_DEPLOYMENTS:
                raise ToolkitError("font_deployment must be emulator or embedded")
        elif not isinstance(value, bool):
            raise ToolkitError(f"{key}: expected boolean")
    if values.get("font_deployment", "emulator") == "embedded" and values.get("build_both_emulator_fonts", False):
        raise ToolkitError("font_deployment=embedded conflicts with build_both_emulator_fonts=true")


def execution_plan(entry: Mapping[str, Any]) -> dict[str, Any]:
    values = entry["options"]
    plan: dict[str, Any] = {}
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
        plan["translation"] = {
            "draft": "local-model" if backend == "local-openai" else actor,
            "draft_coordinator": actor,
            "backend": backend,
            "second_pass": "skipped" if skip else "required" if values.get("require_two_pass", False) else "not-requested",
            "review": "skipped" if skip else "independent-review" if values.get("require_independent_review", False) else actor,
            "review_required": not skip,
            "subagents_allowed": values["translation_subagents"],
            **{key: values.get(key, False) for key in REVIEW_REQUIREMENTS},
        }
    if "allow_runtime_checks" in values:
        plan["runtime_checks"] = "allowed" if values["allow_runtime_checks"] else "skipped-by-request"
    if "build_hdi_image" in values:
        plan["hdi_image"] = "build-and-verify" if values["build_hdi_image"] else "not-requested"
    if "enable_project_vcs" in values:
        plan["project_version_control"] = {
            "enabled": values["enable_project_vcs"],
            "backend": values.get("project_vcs_backend", "project-selected"),
        }
    return plan


def catalog(skill: str, skills_root: Path = SKILLS) -> dict[str, Any]:
    if not isinstance(skill, str) or not skill or "/" in skill or "\\" in skill or ".." in skill:
        raise ToolkitError("invalid skill name")
    data = read_json(Path(skills_root) / skill / "config" / "options.json")
    if not isinstance(data, dict) or data.get("format") != "pc98-option-catalog-v1" or data.get("skill") != skill:
        raise ToolkitError("invalid option catalog")
    return data


def validate_value(key: str, value: Any, spec: Mapping[str, Any]) -> None:
    if value is None and spec.get("nullable"):
        return
    kind = spec["type"]
    valid = {
        "boolean": isinstance(value, bool),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "string": isinstance(value, str),
        "strings": isinstance(value, list) and all(isinstance(v, str) for v in value),
    }.get(kind, False)
    if not valid:
        raise ToolkitError(f"{key}: expected {kind}")
    if kind in ("integer", "number"):
        if not math.isfinite(value) or value < spec.get("minimum", -math.inf) or value > spec.get("maximum", math.inf):
            raise ToolkitError(f"{key}: outside allowed range")
    values = value if kind == "strings" else [value]
    if "choices" in spec and any(v not in spec["choices"] for v in values):
        raise ToolkitError(f"{key}: allowed values are {spec['choices']}")


def project_catalog() -> dict[str, Any]:
    return dict(read_json(Path(__file__).with_name("project_options.json")))


def resolve_one(
    path: str | Path,
    skills_root: Path = SKILLS,
    project_options: Mapping[str, Any] | None = None,
    *,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Parse one external configuration into its effective options."""
    path = Path(path).resolve()
    return _resolve_one(path, read_json(path), skills_root, project_options, project_root)


def _context_file(path: str | Path, spec: Mapping[str, Any], key: str) -> dict[str, Any]:
    source = Path(path).resolve()
    info: dict[str, Any] = {"path": str(source)}
    if source.is_file():
        raw = source.read_bytes()
        info["sha256"] = digest(raw)
        if spec.get("context", {}).get(key, {}).get("json"):
            info["settings"] = json.loads(raw.decode("utf-8-sig"))
    return info


def _resolve_one(
    path: Path,
    raw: Any,
    skills_root: Path,
    project_options: Mapping[str, Any] | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    if not isinstance(raw, dict) or raw.get("format") != CONFIG_FORMAT:
        raise ToolkitError(f"expected {CONFIG_FORMAT}")
    if not isinstance(raw.get("options", {}), dict) or not isinstance(raw.get("context", {}), dict):
        raise ToolkitError("options and context must be objects")
    if not isinstance(raw.get("skill"), str):
        raise ToolkitError("skill must be a name")
    spec = catalog(raw["skill"], skills_root)
    for key, filename in raw.get("context", {}).items():
        if key not in spec.get("context", {}) or not isinstance(filename, str) or not filename:
            raise ToolkitError(f"unknown context key or invalid path: {key}")
    supplied = dict(raw.get("options", {}))
    if "actions" in supplied:
        supplied.pop("actions")
        print("Legacy options.actions is retired; commands are selected by the caller.", file=sys.stderr)
    context = raw.get("context", {})
    if set(supplied) - set(spec["options"]):
        raise ToolkitError(f"unknown options: {sorted(set(supplied) - set(spec['options']))}")
    project_overrides = {k: v for k, v in (project_options or {}).items() if k in spec["options"]}
    effective = {}
    for key, definition in spec["options"].items():
        value = copy.deepcopy(project_overrides.get(key, supplied.get(key, definition["default"])))
        validate_value(key, value, definition)
        if definition.get("path") and value is not None:
            base = project_root if key in project_overrides and project_root else path.parent
            value = [str((base / v).resolve()) for v in value] if isinstance(value, list) else str((base / value).resolve())
        effective[key] = value
    validate_run_options({key: value for key, value in effective.items() if key in RUN_OPTION_KEYS})
    validate_review_options(effective)
    files = {key: _context_file(path.parent / value, spec, key) for key, value in context.items()}
    result: dict[str, Any] = {"skill": raw["skill"], "options": effective, "context": files}
    if project_overrides:
        result["project_overrides"] = project_overrides
    result["execution_plan"] = execution_plan(result)
    return {**result, "fingerprint": fingerprint(result)}


def validate_project_options(run_options: Any, translation_options: Any) -> dict[str, Any]:
    """Validate the two persisted option groups with the same rules as project configs."""
    validate_run_options(run_options)
    if not isinstance(translation_options, dict) or set(translation_options) - set(TRANSLATION_OPTION_KEYS):
        raise ToolkitError("translation_options contains unknown settings")
    if translation_options:
        definitions = project_catalog()
        for key, value in translation_options.items():
            validate_value(key, value, definitions[key])
    project_options = {**run_options, **translation_options}
    validate_review_options(project_options)
    return project_options


def resolve(
    path: str | Path, skills_root: Path = SKILLS, selected: Sequence[str] | None = None
) -> dict[str, dict[str, Any]]:
    path = Path(path).resolve()
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise ToolkitError("config must be a JSON object")
    if raw.get("format") == CONFIG_FORMAT:
        one = _resolve_one(path, raw, skills_root)
        if selected and set(selected) != {one["skill"]}:
            raise ToolkitError("skill is absent from config")
        return {one["skill"]: one}
    if raw.get("format") != PROJECT_FORMAT or not isinstance(raw.get("skills"), dict) or not raw["skills"]:
        raise ToolkitError(f"expected {CONFIG_FORMAT} or nonempty {PROJECT_FORMAT}")
    project_options = validate_project_options(raw.get("run_options", {}), raw.get("translation_options", {}))
    if selected and not set(selected) <= set(raw["skills"]):
        raise ToolkitError("skill is absent from project config")
    entries = {}
    for skill, filename in raw["skills"].items():
        if selected and skill not in selected:
            continue
        if not isinstance(filename, str) or not filename:
            raise ToolkitError(f"expected filename for {skill}")
        one = resolve_one(path.parent / filename, skills_root, project_options, project_root=path.parent)
        if one["skill"] != skill:
            raise ToolkitError(f"project key and skill config disagree: {skill}")
        entries[skill] = one
    return entries


def inherit(
    entries: Mapping[str, dict[str, Any]], skill: str, shared: str, skills_root: Path = SKILLS
) -> dict[str, Any]:
    """Hand off resolved entries to a shared skill."""
    spec = catalog(skill, skills_root)
    if shared not in spec.get("shared", {}):
        raise ToolkitError(f"{skill} does not hand off options to {shared}")
    entry = entries[skill]
    return {
        "format": "pc98-shared-options-v1",
        "from_skill": skill,
        "to_skill": shared,
        "fingerprint": entry["fingerprint"],
        "options": {k: entry["options"][k] for k in spec["shared"][shared]},
        "context": entry["context"],
    }


def _parsers(parser: argparse.ArgumentParser) -> Iterator[argparse.ArgumentParser]:
    yield parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for sub in action.choices.values():
                yield from _parsers(sub)


def _command(parser: argparse.ArgumentParser, argv: Sequence[str]) -> str | None:
    choices = next((a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction)), {})
    args = iter(argv)
    for arg in args:
        if arg in choices:
            return arg
        action = parser._option_string_actions.get(arg)
        if action and action.nargs != 0:
            for _ in range(action.nargs if isinstance(action.nargs, int) else 1):
                next(args, None)
    return None


def _parse(parser: argparse.ArgumentParser, args: Sequence[str]) -> argparse.Namespace:
    defaults = {}
    for sub in _parsers(parser):
        for action in sub._actions:
            if isinstance(action, argparse._AppendAction) and action.default:
                defaults[action.dest] = action.default
                action.default = argparse.SUPPRESS
    result = parser.parse_args(args)
    for dest, default in defaults.items():
        if not hasattr(result, dest):
            setattr(result, dest, default)
    return result


def configured_args(parser: argparse.ArgumentParser, skill: str, script: str,
                    argv: Sequence[str] | None = None, skills_root: Path = SKILLS) -> argparse.Namespace:
    """Resolve a CLI invocation; --config provides defaults, explicit CLI flags win."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    meta = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    meta.add_argument("--config", type=Path)
    meta.add_argument("--show-options", action="store_true")
    config, remaining = meta.parse_known_args(arguments)
    if not config.config:
        if config.show_options:
            parser.error("--show-options requires --config")
        result = _parse(copy.deepcopy(parser), remaining)
        result.pc98_options = {}
        result.pc98_context = {}
        return result
    if "--help" in remaining or "-h" in remaining:
        return parser.parse_args(remaining)
    try:
        entries = resolve(config.config, skills_root, [skill])
        entry = entries[skill]
        spec = catalog(skill, skills_root)
        command = _command(parser, remaining)
        tool = spec["tools"].get(f"{script}:{command}", spec["tools"].get(script, {}))
        bindings = tool.get("arguments", {})
        context_bindings = tool.get("context", {})
        parser = copy.deepcopy(parser)
        for sub in _parsers(parser):
            for action in sub._actions:
                if action.dest in bindings:
                    value = entry["options"][bindings[action.dest]]
                elif action.dest in context_bindings and context_bindings[action.dest] in entry["context"]:
                    value = entry["context"][context_bindings[action.dest]]["path"]
                else:
                    continue
                if value is not None and callable(action.type) and isinstance(value, (str, list)):
                    value = [action.type(v) for v in value] if isinstance(value, list) else action.type(value)
                action.default = value
                if value is not None:
                    action.required = False
                sub._defaults.pop(action.dest, None)
        result = _parse(parser, remaining)
        effective_options = dict(entry["options"])
        for dest, key in bindings.items():
            value = getattr(result, dest)
            effective_options[key] = [str(v) if isinstance(v, Path) else v for v in value] if isinstance(value, list) else str(value) if isinstance(value, Path) else value
        effective_context = dict(entry["context"])
        for dest, key in context_bindings.items():
            context_path = getattr(result, dest, None)
            if context_path and str(Path(context_path).resolve()) != effective_context.get(key, {}).get("path"):
                effective_context[key] = _context_file(context_path, spec, key)
        validate_run_options({k: v for k, v in effective_options.items() if k in RUN_OPTION_KEYS})
        validate_review_options(effective_options)
        if config.show_options:
            shown = {**entry, "options": effective_options, "context": effective_context}
            del shown["fingerprint"]
            shown["execution_plan"] = execution_plan(shown)
            shown["fingerprint"] = fingerprint(shown)
            print(json.dumps({"effective": shown, "tool": script, "execution": False}, ensure_ascii=False, indent=2))
            raise SystemExit(0)
        if script == "run_probe.py" and not getattr(result, "check", False) and not effective_options.get("allow_runtime_checks", True):
            raise ToolkitError("allow_runtime_checks=false")
        if script == "package_gpl_release.py" and not getattr(result, "release_root", None):
            source_mode = effective_options.get("font_sources", "wqy")
            if source_mode == "none" or (source_mode == "profile") != bool(result.profile):
                raise ToolkitError("font_sources must match this source-package operation (wqy or profile)")
        result.pc98_options = effective_options
        result.pc98_context = effective_context
        return result
    except CLI_ERRORS as error:
        parser.error(str(error))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="write skill configs and project index into an options folder")
    init.add_argument("--out-dir", type=Path, required=True)
    init.add_argument("--skill", action="append")
    for command in ("show", "inherit"):
        child = sub.add_parser(command)
        child.add_argument("--config", type=Path, required=True)
        child.add_argument("--skill")
        if command == "inherit":
            child.add_argument("--shared", required=True)
    args = parser.parse_args()
    try:
        if args.command == "init":
            names = list(dict.fromkeys(args.skill or sorted(p.parent.parent.name for p in SKILLS.glob("*/config/defaults.json"))))
            configs = {name: read_json(SKILLS / name / "config" / "defaults.json") for name in names if catalog(name)}
            for filename in [*(name + ".json" for name in names), "project.json"]:
                if (args.out_dir / filename).exists():
                    raise FileExistsError(f"options already exist: {filename}")
            args.out_dir.mkdir(parents=True, exist_ok=True)
            for name, data in configs.items():
                atomic_json(args.out_dir / (name + ".json"), data, overwrite=False)
            defaults = project_catalog()
            run_options = {key: defaults[key]["default"] for key in RUN_OPTION_KEYS}
            translation_options = {key: defaults[key]["default"] for key in TRANSLATION_OPTION_KEYS}
            atomic_json(
                args.out_dir / "project.json",
                {"format": PROJECT_FORMAT, "run_options": run_options, "translation_options": translation_options, "skills": {name: name + ".json" for name in names}},
                overwrite=False,
            )
            result: dict[str, Any] = {"configs": names, "project": str(args.out_dir / "project.json")}
        else:
            entries = resolve(args.config, selected=[args.skill] if args.skill else None)
            if args.command == "show":
                result = {"skills": entries}
            else:
                if len(entries) != 1:
                    raise ToolkitError("inherit requires --skill when config contains multiple skills")
                result = inherit(entries, next(iter(entries)), args.shared)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except CLI_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
