# SPDX-License-Identifier: GPL-2.0-only
"""Build, decode, graph and execute an evidence-bound static opcode interpreter."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from . import report_logs
from .font_codec import load_map
from .io import atomic_json, digest, json_bytes, protect_inputs, publish_directory, read_json, sha256_file
from .op_triage import triage
from .options import ConfiguredParser, configured_args
from .page_graph import read_pages
from .static_adapter import SpecAdapter
from .static_op_spec import FORMAT, load_spec, require
from .static_vm import control_flow, execute, token_record
from .trace_view import TEXT_MODES


def relative(path: str | Path, directory: Path) -> str:
    try:
        return Path(os.path.relpath(path, directory)).as_posix()
    except ValueError:  # Windows cannot express a relative path across drives.
        return str(Path(path).resolve())


def build(spec_path: str | Path, output: Path, *, expected_sha256: str | None = None) -> dict[str, Any]:
    spec = load_spec(spec_path)
    if expected_sha256 is not None:
        require(spec.inputs[0]["sha256"] == expected_sha256, "generated interpreter spec changed")
    output = Path(output).resolve()
    inputs = list(spec.inputs)
    protect_inputs(output, (item["path"] for item in inputs))
    runtime = relative(Path(__file__).resolve().parents[1], output)
    source = relative(spec.path, output)
    # All paths are Python literals. OP data is read as JSON, never interpolated as code.
    generated = (
        "# SPDX-License-Identifier: GPL-2.0-only\n"
        '"""Generated static interpreter; regenerate after changing its bound inputs."""\n'
        "from pathlib import Path\nimport sys\n\n"
        'if "pc98_toolkit" not in sys.modules:\n'
        f"    sys.path.insert(0, str((Path(__file__).parent / {runtime!r}).resolve()))\n"
        "from pc98_toolkit.static_adapter import create_adapter as _create_adapter\n"
        "from pc98_toolkit.static_interpreter import main\n\n"
        "from pc98_toolkit.static_op_spec import FORMAT\n\n"
        f"if FORMAT != {FORMAT!r}:\n"
        '    raise ValueError("incompatible OP specification format")\n\n'
        "def create_adapter(profile, file_entry):\n"
        "    adapter = _create_adapter(profile, file_entry)\n"
        f'    if adapter.spec.inputs[0]["sha256"] != {spec.inputs[0]["sha256"]!r}:\n'
        '        raise ValueError("generated interpreter spec differs from profile")\n'
        "    return adapter\n\n"
        'if __name__ == "__main__":\n'
        f"    raise SystemExit(main(default_spec=(Path(__file__).parent / {source!r}).resolve(),\n"
        f"                          expected_spec_sha256={spec.inputs[0]['sha256']!r}))\n"
    ).encode("utf-8")
    profile = {
        "format": "pc98-op-audit-profile-v1",
        "adapter_id": spec.data["adapter_id"],
        "encoding": spec.data["encoding"],
        "adapter": {"path": "adapter.py", "sha256": digest(generated)},
        "op_spec": {"path": source, "sha256": spec.inputs[0]["sha256"]},
        "dependencies": [
            {"path": relative(item["path"], output), "sha256": item["sha256"]}
            for item in inputs
            if item["role"] != "op_spec"
        ],
        "fixups": {},
    }
    profile_bytes = json_bytes(profile)
    receipt = {
        "format": "pc98-static-interpreter-build-v1",
        "ok": True,
        "adapter_id": spec.data["adapter_id"],
        "semantics_complete": spec.semantics_complete,
        "inputs": inputs,
        "outputs": [
            {"path": "adapter.py", "sha256": digest(generated)},
            {"path": "op-profile.json", "sha256": digest(profile_bytes)},
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pc98-interpreter-", dir=output.parent) as temporary:
        staging = Path(temporary) / "bundle"
        staging.mkdir()
        (staging / "adapter.py").write_bytes(generated)
        (staging / "op-profile.json").write_bytes(profile_bytes)
        (staging / "build.json").write_bytes(json_bytes(receipt))
        publish_directory(staging, output, replace=True)
    return receipt


def decode(
    adapter: SpecAdapter,
    data: bytes,
    file_name: str,
    *,
    pages: dict[str, bytes] | None = None,
    links: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Export all records together so an external entry cannot be joined to its predecessor."""
    require(file_name not in (pages or {}), "duplicate stream")
    sources = {file_name: data, **(pages or {})}
    _, records, _ = read_pages(adapter, sources, links or {}, output=True)
    unknown = {name: [t.offset for t in tokens if t.kind == "unknown"] for name, tokens in records.items()}
    complete = not any(unknown.values())
    return {
        "format": "pc98-stream-manifest-v1",
        "adapter_id": adapter.adapter_id,
        "ok": complete,
        "decode_complete": complete,
        "unknown_offsets": unknown if pages else unknown[file_name],
        "semantics_complete": adapter.spec.semantics_complete,
        "lossless_decode": all(b"".join(t.raw for t in records[k]) == raw for k, raw in sources.items()),
        "files": [
            {
                "file": k,
                "size": len(raw),
                "sha256": digest(raw),
                "records": [token_record(token) for token in records[k]],
            }
            for k, raw in sources.items()
        ],
    }


def _interpreter_parser(default_spec: Path | None) -> ConfiguredParser:
    parser = ConfiguredParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("build", "decode", "cfg", "run", "relocate", "explore", "triage"):
        child = subparsers.add_parser(command)
        child.add_argument("--spec", type=Path, default=default_spec, required=default_spec is None)
        if command == "build":
            child.add_argument("--out-dir", type=Path, required=True)
            continue
        report_logs.add_log_options(child)
        if command == "triage":
            child.add_argument("--input-dir", type=Path, required=True, help="递归扫描脚本目录")
            child.add_argument("--glob", default="**/*", help="相对文件名匹配规则，例如 **/*.BIN")
            child.add_argument("--prefix-bytes", type=int, default=1)
            child.add_argument("--samples", type=int, default=3, help="每组最多列出几个样本")
            child.add_argument("--output", type=Path, required=True)
            continue
        child.add_argument("--font-map", type=Path, help="Decode localized streams or encode edits with this map")
        child.add_argument("--input", type=Path, required=True)
        child.add_argument("--output", type=Path, required=True)
        child.add_argument("--file-name", help="Source-relative stream name used in stable record IDs")
        if command in ("run", "explore"):
            child.add_argument(
                "--text-mode", choices=TEXT_MODES, help="Render text after execution, leaving checks on original bytes"
            )
        if command in ("explore", "cfg", "run", "decode"):
            child.add_argument("--plan", type=Path, required=command == "explore")
        if command == "relocate":
            child.add_argument("--edits", type=Path, required=True, help="Hash-bound JSON edits by record ID")
        if command in ("cfg", "run"):
            child.add_argument("--entry", type=lambda value: int(value, 0), default=0)
        if command == "run":
            child.add_argument("--state", type=Path, help="JSON object with declared initial state overrides")
            child.add_argument("--max-steps", type=int, default=10000)
            child.add_argument("--max-call-depth", type=int, default=128)
    return parser


def _load_plan_pages(args: Any, inputs: list[dict[str, str]]) -> tuple[dict[str, bytes], dict[str, Any]]:
    pages: dict[str, bytes] = {}
    plan: dict[str, Any] = {}
    if getattr(args, "plan", None):
        plan_bytes = args.plan.read_bytes()
        plan = json.loads(plan_bytes)
        inputs.append({"role": "plan", "path": str(args.plan.resolve()), "sha256": digest(plan_bytes)})
        require(
            isinstance(plan, dict)
            and isinstance(plan.get("pages", {}), dict)
            and all(isinstance(p, str) for p in plan.get("pages", {}).values()),
            "invalid pages",
        )
        require(
            isinstance(plan.get("domains", {}), dict) and isinstance(plan.get("links", {}), dict),
            "invalid domains or links",
        )
        for name, path in plan.pop("pages", {}).items():
            page = (args.plan.parent / path).resolve()
            pages[name] = page.read_bytes()
            inputs.append({"role": "page", "path": str(page), "sha256": digest(pages[name])})
        protect_inputs(args.output, [i["path"] for i in inputs])
        if args.command != "explore":
            require(plan.keys() <= {"links"}, "decode/cfg/run plans accept pages and links only")
    return pages, plan


def main(
    argv: Sequence[str] | None = None, *, default_spec: Path | None = None, expected_spec_sha256: str | None = None
) -> int:
    parser = _interpreter_parser(default_spec)
    args = configured_args(parser, "build-pc98-text-toolchain", "static_interpreter.py", argv)
    try:
        if args.command == "build":
            result = build(args.spec, args.out_dir, expected_sha256=expected_spec_sha256)
        else:
            report_logs.preflight(args, args.output)
            spec = load_spec(args.spec)
            if expected_spec_sha256 is not None:
                require(spec.inputs[0]["sha256"] == expected_spec_sha256, "generated interpreter spec changed")
            if args.command == "triage":
                require(
                    not args.log_dir or not args.log_dir.resolve().is_relative_to(args.input_dir.resolve()),
                    "请把日志写在脚本目录外",
                )
                result = triage(spec, args.input_dir, args.output, args.glob, args.prefix_bytes, args.samples)
                atomic_json(args.output, result)
                if args.log_dir or args.summary:
                    report_logs.emit(result, args, args.output)
                else:
                    print(
                        json.dumps(
                            {
                                "checked": result["checked"],
                                "decoded": result["decoded"],
                                "top": result["groups"][:5],
                                "output": str(args.output),
                            },
                            ensure_ascii=False,
                        )
                    )
                return 0 if result["ok"] else 1
            data = args.input.read_bytes()
            file_name = args.file_name or args.input.name
            parts = PurePosixPath(file_name)
            require(
                file_name
                and not parts.is_absolute()
                and ".." not in parts.parts
                and ":" not in file_name
                and "\\" not in file_name,
                "file-name must be source-relative",
            )
            inputs = [
                *spec.inputs,
                {"role": "consumer_stream", "path": str(args.input.resolve()), "sha256": digest(data)},
            ]
            font_map = None
            if args.font_map:
                inputs.append(
                    {"role": "font_map", "path": str(args.font_map.resolve()), "sha256": sha256_file(args.font_map)}
                )
                font_map = load_map(args.font_map)
            adapter = SpecAdapter(spec, file_name, font_map=font_map)
            initial = None
            if args.command == "run" and args.state:
                state_hash = sha256_file(args.state)
                initial = read_json(args.state)
                inputs.append({"role": "initial_state", "path": str(args.state.resolve()), "sha256": state_hash})
            require(
                args.output.resolve() not in {Path(item["path"]) for item in inputs},
                "output must differ from all inputs",
            )
            pages, plan = _load_plan_pages(args, inputs)
            if args.command == "explore":
                from .routes import explore

                require(
                    plan.keys() <= {"domains", "entry", "links", "max_paths", "max_steps", "layout", "text_mode"},
                    "invalid plan",
                )
                if args.text_mode:
                    plan["text_mode"] = args.text_mode
                result = explore(adapter, data, pages=pages, **{"domains": {}, **plan})
            elif args.command == "relocate":
                from .relocation import rebuild_directory

                result = rebuild_directory(adapter, data, args.edits, args.output, inputs)
            elif args.command == "decode":
                result = decode(adapter, data, file_name, pages=pages, **plan)
            elif args.command == "cfg":
                result = control_flow(adapter, data, args.entry, pages=pages, **plan)
            else:
                result = execute(
                    adapter,
                    data,
                    entry=args.entry,
                    initial_state=initial,
                    max_steps=args.max_steps,
                    max_call_depth=args.max_call_depth,
                    text_mode=args.text_mode or "original",
                    pages=pages,
                    **plan,
                )
            if args.command != "relocate":
                result.update(adapter_id=adapter.adapter_id, inputs=inputs)
                atomic_json(args.output, result)
        if args.command != "build" and (args.log_dir or args.summary):
            source = args.output / "relocation.json" if args.command == "relocate" else args.output
            report_logs.emit(result, args, source)
            return 0 if result["ok"] else 1
        print(
            json.dumps(
                {
                    "ok": result["ok"],
                    "command": args.command,
                    "output": str(args.out_dir if args.command == "build" else args.output),
                    "status": result.get("status"),
                },
                ensure_ascii=False,
            )
        )
        return 0 if result["ok"] else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
