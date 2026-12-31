#!/usr/bin/env python3
"""Run an explicit, hash-pinned PC-98 probe in a fresh DOSBox-X directory."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def relative(value):
    if not isinstance(value, str) or not value or any(c in value for c in "\r\n\0"):
        raise ValueError("Expected a nonempty relative file path")
    normalized = value.replace("\\", "/")
    path = Path(normalized)
    if (
        path.is_absolute()
        or PureWindowsPath(value).root
        or PureWindowsPath(value).drive
        or ".." in path.parts
        or ":" in normalized
    ):
        raise ValueError(f"Path must stay relative: {value}")
    if path.as_posix() == "." or any(c in normalized for c in '"<>|&'):
        raise ValueError(f"Unsupported DOS path: {value}")
    return path


def inside(root, value):
    path = (root / relative(value)).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Input leaves the game directory: {value}")
    return path


def checked_hash(path, expected):
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise ValueError(f"Missing SHA-256 for {path}")
    if not path.is_file():
        raise FileNotFoundError(path)
    actual = digest(path)
    if actual != expected.lower():
        raise ValueError(f"SHA-256 mismatch: {path}")
    return actual


def _preflight_io(plan, plan_path, source):
    raw_inputs = plan.get("inputs", [])
    raw_outputs = plan.get("outputs", [])
    if not raw_inputs or not raw_outputs:
        raise ValueError("inputs and outputs must both be nonempty")
    reserved = {"probe.conf", "emulator.log", "run-report.json"}
    targets = set()
    inputs = []
    for entry in raw_inputs:
        src = inside(source, entry["source"])
        target = relative(entry.get("target", entry["source"]))
        key = target.as_posix().casefold()
        if key in targets or key in reserved:
            raise ValueError(f"Duplicate or reserved input target: {target}")
        targets.add(key)
        inputs.append({"source": src, "target": target, "sha256": checked_hash(src, entry["sha256"])})
    font_spec = plan["font"]
    mode = font_spec["mode"]
    if mode not in ["bmp", "rom"]:
        raise ValueError("Font mode must be bmp or rom")
    font_path = Path(font_spec["path"])
    if not font_path.is_absolute():
        font_path = plan_path.parent / font_path
    font_path = font_path.resolve()
    font_hash = checked_hash(font_path, font_spec["sha256"])
    font_target = "PROBEFNT.BMP" if mode == "bmp" else "FONT.ROM"
    if font_target.casefold() in targets:
        item = next(x for x in inputs if x["target"].as_posix().casefold() == font_target.casefold())
        if item["sha256"] != font_hash:
            raise ValueError("Explicit font conflicts with an input file")
    outputs = []
    output_names = set()
    for entry in raw_outputs:
        path = relative(entry["path"])
        key = path.as_posix().casefold()
        length = entry["bytes"]
        if isinstance(length, bool) or not isinstance(length, int) or length < 0:
            raise ValueError("Output bytes must be a nonnegative integer")
        if key in targets | reserved | {font_target.casefold()} or key in output_names:
            raise ValueError(f"Output overlaps an input, reserved path or output: {path}")
        output_names.add(key)
        outputs.append({"path": path, "bytes": length})
    return inputs, outputs, targets, font_path, font_hash, font_target, mode


def preflight(args):
    plan_path = args.plan.resolve()
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    defaults = getattr(args, "pc98_options", {})
    configurable = ("timeout_seconds", "cycles", "font_port_readback", "font_log_marker")
    plan = {**{k: defaults[k] for k in configurable if defaults.get(k) is not None}, **plan}
    source = args.game_dir.resolve()
    destination = args.out_dir.resolve()
    emulator = args.emulator.resolve()
    if not source.is_dir() or not emulator.is_file():
        raise FileNotFoundError("Game directory or emulator is missing")
    if destination == source or destination.is_relative_to(source) or source.is_relative_to(destination):
        raise ValueError("out_dir must not overlap game_dir")
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("probe requires an empty output directory")
    inputs, outputs, targets, font_path, font_hash, font_target, mode = _preflight_io(plan, plan_path, source)
    entrypoint = relative(plan["entry"])
    if not all(
        re.fullmatch(r"[A-Za-z0-9_!#$'()@~{}-]{1,8}(?:\.[A-Za-z0-9_!#$'()@~{}-]{1,3})?", part)
        for part in entrypoint.parts
    ):
        raise ValueError("entry must use DOS 8.3 path components")
    if entrypoint.as_posix().casefold() not in targets:
        raise ValueError("The DOS entrypoint must be one of the copied inputs")
    arguments = plan.get("args", [])
    if not isinstance(arguments, list) or any(
        not isinstance(x, str) or any(ord(c) < 32 or ord(c) == 127 or c in '"<>|&%^^' for c in x) for x in arguments
    ):
        raise ValueError("args must be a list of literal DOS arguments")
    timeout = plan.get("timeout_seconds", 40)
    cycles = plan.get("cycles", 12000)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 600:
        raise ValueError("timeout_seconds must be in 1..600")
    if isinstance(cycles, bool) or not isinstance(cycles, int) or cycles < 1:
        raise ValueError("cycles must be a positive integer")
    # Reject ambiguous nested file paths (e.g. an input file also used as a directory).
    paths = [x["target"] for x in inputs] + [x["path"] for x in outputs] + [Path(font_target)]
    for left in paths:
        for right in paths:
            if left != right and left.as_posix().casefold() in [p.as_posix().casefold() for p in right.parents]:
                raise ValueError(f"File/directory conflict: {left}, {right}")
    return {
        "plan": plan,
        "plan_path": plan_path,
        "source": source,
        "out": destination,
        "emulator": emulator,
        "inputs": inputs,
        "outputs": outputs,
        "font": font_path,
        "font_hash": font_hash,
        "font_target": font_target,
        "mode": mode,
        "entry": entrypoint,
        "args": arguments,
        "timeout": timeout,
        "cycles": cycles,
        "run_options": defaults,
    }


def config_text(job):
    font = job["font_target"] if job["mode"] == "bmp" else ""
    entry = job["entry"].as_posix().replace("/", "\\")
    command = " ".join([entry, *(f'"{x}"' if not x or " " in x else x for x in job["args"])])
    settings = job.get("run_options", {})
    extra = "\npc-98 chargen vsync-limited access=false" if job["plan"].get("font_port_readback", False) else ""
    return f"""[sdl]
fullscreen=false
autolock=false
output={settings.get("output", "surface")}
[dosbox]
machine=pc98
memsize={settings.get("memsize", 16)}
[render]
aspect=false
scaler=none
[cpu]
core={settings.get("cpu_core", "normal")}
cycles=fixed {job["cycles"]}
[pc98]
pc-98 try font rom={"false" if job["mode"] == "bmp" else "true"}
pc-98 anex86 font={font}{extra}
[autoexec]
mount c "."
c:
{command}
exit
"""


def run(job):
    settings = job.get("run_options", {})
    if settings.get("allow_runtime_checks") is False:
        raise ValueError("allow_runtime_checks=false disables emulator execution")
    out = job["out"]
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "ok": False,
        "emulator": str(job["emulator"]),
        "emulator_sha256": digest(job["emulator"]),
        "plan_sha256": digest(job["plan_path"]),
        "working_directory": str(out),
        "font": {"source": str(job["font"]), "sha256": job["font_hash"], "mode": job["mode"]},
        "inputs": [],
        "outputs": [],
    }
    report["run_options"] = settings
    report["effective_plan"] = job["plan"]
    started = time.monotonic()
    proc = None
    try:
        for item in job["inputs"]:
            target = out / item["target"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item["source"], target)
            report["inputs"].append({"path": item["target"].as_posix(), "sha256": item["sha256"]})
        shutil.copyfile(job["font"], out / job["font_target"])
        for item in job["outputs"]:
            (out / item["path"]).parent.mkdir(parents=True, exist_ok=True)
        config = out / "probe.conf"
        config.write_text(config_text(job), encoding="utf-8")
        report["config_sha256"] = digest(config)
        startup = None
        if sys.platform == "win32":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 0
        with (out / "emulator.log").open("wb") as log:
            proc = subprocess.Popen(
                [str(job["emulator"]), "-conf", str(config), "-noconsole"],
                cwd=out,
                stdout=log,
                stderr=subprocess.STDOUT,
                startupinfo=startup,
            )
            report["owned_pid"] = proc.pid
            stable = 0
            deadline = time.monotonic() + job["timeout"]
            try:
                while time.monotonic() < deadline:
                    complete = all(
                        (out / item["path"]).is_file() and (out / item["path"]).stat().st_size == item["bytes"]
                        for item in job["outputs"]
                    )
                    stable = stable + 1 if complete else 0
                    if complete and (stable >= settings.get("stable_polls", 3) or proc.poll() is not None):
                        break
                    if proc.poll() is not None:
                        raise RuntimeError(f"Emulator exited before expected outputs: {proc.returncode}")
                    time.sleep(settings.get("poll_seconds", 0.2))
                else:
                    raise TimeoutError("Probe did not produce all expected file sizes before timeout")
            finally:
                if proc.poll() is None:
                    report["stop_reason"] = "terminated_owned_probe"
                    proc.terminate()
                    try:
                        proc.wait(timeout=settings.get("terminate_timeout_seconds", 5))
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=settings.get("kill_timeout_seconds", 5))
                        report["stop_reason"] = "killed_owned_probe_after_termination_timeout"
                else:
                    report["stop_reason"] = "probe_exited"
                report["process_returncode"] = proc.returncode
        log_text = (out / "emulator.log").read_text(encoding="utf-8", errors="replace")
        default_marker = "ANEX86.BMP/FREECG98.BMP font loaded" if job["mode"] == "bmp" else "FONT.ROM loaded"
        marker = job["plan"].get("font_log_marker", default_marker)
        if not isinstance(marker, str) or not marker or marker not in log_text:
            raise RuntimeError("Expected font loader confirmation is absent; inspect this emulator version/config")
        report["font"]["loader_log_marker"] = marker
        if report["stop_reason"] == "probe_exited" and report["process_returncode"] != 0:
            raise RuntimeError(f"Emulator exited abnormally: {report['process_returncode']}")
        versions = re.findall(r"DOSBox-X version ([^\r\n]+)", log_text)
        report["emulator_version_from_log"] = versions[-1] if versions else None
        for item in job["outputs"]:
            path = out / item["path"]
            if path.stat().st_size != item["bytes"]:
                raise RuntimeError(f"Output changed after process cleanup: {path}")
            report["outputs"].append(
                {"path": item["path"].as_posix(), "bytes": path.stat().st_size, "sha256": digest(path)}
            )
        report["ok"] = True
    except (ValueError, RuntimeError, TimeoutError, OSError) as error:
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        (out / "run-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = ConfiguredParser(description=__doc__)
    for option in ["plan", "game-dir", "out-dir", "emulator"]:
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="Validate all paths/hashes without writing or launching")
    args = configured_args(parser, "debug-pc98-dosbox-x", "run_probe.py")
    if not args.check and not args.pc98_options.get("allow_runtime_checks", True):
        parser.error("allow_runtime_checks=false")
    try:
        job = preflight(args)
        report = (
            {"ok": True, "preflight_only": True, "inputs": len(job["inputs"]), "outputs": len(job["outputs"])}
            if args.check
            else run(job)
        )
    except (ValueError, RuntimeError, TimeoutError, OSError) as error:
        report = {"ok": False, "error": f"{type(error).__name__}: {error}"}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
