#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline production commands; paths inside a plan are relative to that plan."""

import argparse
import json
from pathlib import Path
import sys
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit import cd_image, disc, guides, layout, multimedia, patches, saves, targets, voices
from pc98_toolkit.io import atomic_json, atomic_write, protect_inputs, read_json
from pc98_toolkit.errors import require
from pc98_toolkit import report_logs


def process(task, plan, out):
    if task == "build":
        return targets.build_targets(plan, out)
    if task == "migrate":
        return saves.migrate(plan, out)
    config = read_json(plan)
    inputs = [plan]

    def path(key):
        p = plan.parent / config[key]
        inputs.append(p)
        return p

    def source(key):
        return read_json(path(key))

    if task == "patch":
        protect_inputs(out, inputs)
        patches.pack(path("original"), path("target"), config["files"], out)
    elif task in ("install", "restore"):
        protect_inputs(out, inputs)
        patches.install(path("original"), path("package"), out, restore=task == "restore")
    elif task == "iso":
        root = path("root")
        require(not out.resolve().is_relative_to(root.resolve()), "output inside source")
        files = {k: patches.source_path(root, v).read_bytes() for k, v in config["files"].items()}
        protect_inputs(out, inputs)
        atomic_write(out, cd_image.build_iso(files, config.get("volume", "PC98")), overwrite=False)
    elif task == "extract":
        iso = path("image").read_bytes()
        protect_inputs(out, inputs)
        targets.publish(out, disc.extract_iso(iso, encoding=config.get("encoding", "cp932")))
    elif task == "guide":
        report = guides.guide(
            source("routes"), config["goals"], path("save").read_bytes() if "save" in config else None
        )
        protect_inputs(out, inputs)
        atomic_write(out, report.encode("utf8"), overwrite=False)
    else:
        if task == "inspect":
            result = disc.inspect_raw(
                path("image").read_bytes(),
                path("sheet").read_text(encoding="utf-8-sig"),
                path("sub").read_bytes() if "sub" in config else None,
            )
        elif task == "screen":
            trace = source("trace")
            require(trace.get("text_mode","original")=="original","layout requires original text")
            require(trace.get("complete") is True, "incomplete trace")
            result = layout.audit_screen(trace["events"], source("profile"))
        elif task == "wrap":
            window = layout.Window(**config["window"])
            result = {"text": layout.reflow(config["text"], window, config.get("widths", {}), config.get("values", {}))}
        elif task == "roles":
            problems = guides.speakers(source("lines"), config["rules"])
            result = {"ok": not problems, "findings": problems}
        elif task == "voices":
            clips, lines = source("clips"), source("lines")
            result = {"review": voices.candidates(lines, clips, config.get("limit", 5))}
            if "bindings" in config:
                index = voices.review(lines, clips, source("bindings"))
                result.update(index)
                result["actions"] = voices.playback(index, config.get("events", []))
            if "root" in config:
                result["recordings"] = multimedia.verify_clips(path("root"), clips)
        elif task == "windows":
            tables = {}
            for stream, name in config["maps"].items():
                inputs.append(plan.parent / name)
                tables[stream] = read_json(inputs[-1])
            result = {"windows": multimedia.move_windows(source("windows"), tables)}
        else:
            result = {"events": multimedia.cues(config["events"], config["confirmed"])}
        protect_inputs(out, inputs)
        atomic_json(out, result, overwrite=False)
        return result
    return {"ok": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        choices=[
            "build",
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
        ],
    )
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    report_logs.add_log_options(parser)
    args = parser.parse_args(argv)
    try:
        report_logs.preflight(args,args.out)
        result = process(args.task, args.plan, args.out)
        ok = result.get("ok", True)
        source = None if args.task in ("install","restore","guide","extract","patch","iso","build","migrate") else args.out
        if args.log_dir or (args.summary and source):
            report_logs.emit(result,args,source)
        else:
            print(json.dumps({"ok": ok, "output": str(args.out)}, ensure_ascii=False))
        return 0 if ok else 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, wave.Error, EOFError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
