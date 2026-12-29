#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline production commands; paths inside a plan are relative to that plan."""

import argparse
import json
from pathlib import Path
import wave

from pc98_toolkit.io import atomic_json, atomic_write, protect_inputs, read_json, source_path, publish
from pc98_toolkit.errors import require
from pc98_toolkit import report_logs


TASKS = [
    "build",
    "impact",
    "migrate",
    "patch",
    "install",
    "restore",
    "iso",
    "extract",
    "inspect",
    "guide",
    "screen",
    "wrap",
    "roles",
    "voices",
    "windows",
    "cues",
]


def process(task, plan, out, *, baseline=None):
    require(task in TASKS, f"unknown production task: {task}")
    if task not in ("impact", "build") and baseline is not None:
        raise ValueError("baseline applies only to impact or build")
    if task == "impact":
        from pc98_toolkit import targets

        require(baseline is not None, "impact requires --baseline")
        return targets.save_impact(plan, baseline, out)
    if task == "build":
        from pc98_toolkit import targets

        return targets.build_targets(plan, out, baseline=baseline)
    if task == "migrate":
        from pc98_toolkit import saves

        return saves.migrate(plan, out)
    config = read_json(plan)
    inputs = [plan]

    def path(key):
        p = plan.parent / config[key]
        inputs.append(p)
        return p

    def source(key):
        return read_json(path(key))

    def lines_for_review():
        if "manifest" not in config:
            return source("lines")
        from pc98_toolkit import text_manifest

        require("lines" not in config, "choose either lines or manifest")
        layers = [plan.parent / item for item in config.get("overrides", [])]
        inputs.extend(layers)
        rows = text_manifest.effective_records(text_manifest.load(path("manifest")), layers)
        return [
            {**r, "scene": r.get("scene", ""), "text": r["effective_text"]} for r in rows if r["scope"] == "editable"
        ]

    if task == "patch":
        from pc98_toolkit import patches

        original, target = path("original"), path("target")
        protect_inputs(out, inputs)
        patches.pack(original, target, config["files"], out)
    elif task in ("install", "restore"):
        from pc98_toolkit import patches

        original, package = path("original"), path("package")
        protect_inputs(out, inputs)
        patches.install(original, package, out, restore=task == "restore")
    elif task == "iso":
        from pc98_toolkit import cd_image

        root = path("root")
        require(not out.resolve().is_relative_to(root.resolve()), "output inside source")
        files = {k: source_path(root, v).read_bytes() for k, v in config["files"].items()}
        protect_inputs(out, inputs)
        atomic_write(
            out,
            cd_image.build_iso(files, config.get("volume", "PC98"), lbn_base=config.get("lbn_base", 0)),
            overwrite=False,
        )
    elif task == "extract":
        from pc98_toolkit import disc

        iso = path("image").read_bytes()
        protect_inputs(out, inputs)
        publish(
            out, disc.extract_iso(iso, encoding=config.get("encoding", "cp932"), lbn_base=config.get("lbn_base", 0))
        )
    elif task == "guide":
        from pc98_toolkit import guides

        report = guides.guide(
            source("routes"), config["goals"], path("save").read_bytes() if "save" in config else None
        )
        protect_inputs(out, inputs)
        atomic_write(out, report.encode("utf8"), overwrite=False)
    else:
        if task == "inspect":
            from pc98_toolkit import disc

            result = disc.inspect_raw(
                path("image").read_bytes(),
                path("sheet").read_text(encoding="utf-8-sig"),
                path("sub").read_bytes() if "sub" in config else None,
                lbn_origin=config.get("lbn_origin", "track"),
            )
        elif task == "screen":
            from pc98_toolkit import layout

            trace = source("trace")
            require(trace.get("text_mode", "original") == "original", "layout requires original text")
            require(trace.get("complete") is True, "incomplete trace")
            result = layout.audit_screen(trace["events"], source("profile"))
        elif task == "wrap":
            from pc98_toolkit import layout

            window = layout.Window(**config["window"])
            result = {
                "text": layout.reflow(
                    config["text"],
                    window,
                    config.get("widths", {}),
                    config.get("values", {}),
                    inline_controls=config.get("inline_controls", ()),
                )
            }
        elif task == "roles":
            from pc98_toolkit import guides

            problems = guides.speakers(lines_for_review(), config["rules"])
            result = {"ok": not problems, "findings": problems}
        elif task == "voices":
            from pc98_toolkit import voices, multimedia

            clips, lines = source("clips"), lines_for_review()
            result = {"review": voices.candidates(lines, clips, config.get("limit", 5))}
            if "bindings" in config:
                index = voices.review(lines, clips, source("bindings"))
                result.update(index)
                result["actions"] = voices.playback(index, config.get("events", []))
            if "root" in config:
                result["recordings"] = multimedia.verify_clips(path("root"), clips)
        elif task == "windows":
            from pc98_toolkit import multimedia

            tables = {}
            for stream, name in config["maps"].items():
                inputs.append(plan.parent / name)
                tables[stream] = read_json(inputs[-1])
            result = {"windows": multimedia.move_windows(source("windows"), tables)}
        else:
            from pc98_toolkit import multimedia

            result = {"events": multimedia.cues(config["events"], config["confirmed"])}
        protect_inputs(out, inputs)
        atomic_json(out, result, overwrite=False)
        return result
    return {"ok": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        choices=TASKS,
    )
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="Read-only prior target directory for impact or build")
    report_logs.add_log_options(parser)
    from pc98_toolkit.options import configured_args

    args = configured_args(parser, "build-pc98-release", "production.py", argv)
    try:
        report_logs.preflight(args, args.out, *([args.baseline] if args.baseline else []))
        result = process(args.task, args.plan, args.out, baseline=args.baseline)
        ok = result.get("ok", True)
        source = (
            None
            if args.task in ("install", "restore", "guide", "extract", "patch", "iso", "build", "migrate")
            else args.out
        )
        if args.log_dir or (args.summary and source):
            report_logs.emit(result, args, source)
        else:
            print(json.dumps({"ok": ok, "output": str(args.out)}, ensure_ascii=False))
        return 0 if ok else 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, wave.Error, EOFError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
