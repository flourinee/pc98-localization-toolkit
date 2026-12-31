#!/usr/bin/env python3
"""Read complete rendered audio and validate declared ending evidence and sample statistics."""

import json
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.binary import check_int
from pc98_toolkit.io import CLI_ERRORS, atomic_write, digest, json_bytes, sha256_file
from pc98_toolkit.music import audit_loop, check_volume
from pc98_toolkit.native import resolve

_SKILLS = Path(__file__).resolve().parents[2]


def sha(path: Path) -> str:
    return sha256_file(path)


def nonnegative(value: float, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{label} must be finite and nonnegative")
    return value


def scan_wav(path: Path, read_frames: int = 65536) -> dict[str, Any]:
    if not 1 <= read_frames <= 1048576:
        raise ValueError("read_frames must be in 1..1048576")
    try:
        return _scan_pcm(path, read_frames)
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"invalid WAV: {exc}") from exc


def _scan_pcm(path: Path, read_frames: int) -> dict[str, Any]:
    with wave.open(str(path), "rb") as audio:
        channels, width, rate, frames = (
            audio.getnchannels(),
            audio.getsampwidth(),
            audio.getframerate(),
            audio.getnframes(),
        )
        if channels < 1 or rate < 1 or width not in (1, 2, 3, 4) or audio.getcomptype() != "NONE":
            raise ValueError("unsupported PCM representation")
        expected = frames * channels * width
        read_bytes = count = full_scale = nonzero = 0
        peak, square = 0, 0
        low, high = -(1 << (width * 8 - 1)), (1 << (width * 8 - 1)) - 1
        scan = resolve("pcm_stats", _SKILLS)
        while True:
            raw = audio.readframes(read_frames)
            if not raw:
                break
            read_bytes += len(raw)
            if len(raw) % (channels * width):
                raise ValueError("truncated PCM frame")
            if scan:
                samples, active, full, maximum, upper, lower = scan(raw, width)
                count += samples
                nonzero += active
                full_scale += full
                peak = max(peak, maximum)
                square += (upper << 64) | lower
                continue
            for pos in range(0, len(raw), width):
                sample = raw[pos] - 128 if width == 1 else int.from_bytes(raw[pos : pos + width], "little", signed=True)
                count += 1
                nonzero += sample != 0
                full_scale += sample in (low, high)
                peak = max(peak, abs(sample))
                square += sample * sample
        if read_bytes != expected or not count:
            raise ValueError("truncated or empty PCM data")
        return {
            "channels": channels,
            "sample_width": width,
            "sample_rate": rate,
            "frames": frames,
            "duration_seconds": frames / rate,
            "nonzero_samples": nonzero,
            "full_scale_samples": full_scale,
            "peak": peak,
            "rms": math.sqrt(square / count),
            "fully_read": True,
        }


def _decode_track_stats(
    path: Path,
    ffmpeg: str | Path | None,
    read_frames: int,
    decode_codec: str,
    timeout: float,
) -> tuple[dict[str, Any] | None, str | Path | None]:
    with path.open("rb") as stream:
        header = stream.read(12)
    if header[:4] == b"RIFF" and header[8:12] == b"WAVE":
        return scan_wav(path, read_frames), "stdlib PCM WAV"
    decoder = ffmpeg or shutil.which("ffmpeg")
    if not decoder:
        return None, None
    with tempfile.TemporaryDirectory(prefix="pc98-audio-") as temp:
        decoded = Path(temp) / "decoded.wav"
        result = subprocess.run(
            [
                str(decoder),
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-err_detect",
                "explode",
                "-i",
                str(path),
                "-map",
                "0:a",
                "-c:a",
                decode_codec,
                "-f",
                "wav",
                str(decoded),
            ],
            capture_output=True,
            timeout=timeout,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode:
            raise ValueError("full decode failed: " + result.stderr.strip())
        return scan_wav(decoded, read_frames), decoder


def audit_track(
    track: dict[str, Any],
    root: Path,
    ffmpeg: str | Path | None = None,
    read_frames: int = 65536,
    decode_codec: str = "pcm_s16le",
) -> dict[str, Any]:
    report: dict[str, Any] = {"status": "failed", "problems": []}
    try:
        path = (root / track["path"]).resolve()
        report["path"] = str(path)
        if sha(path) != track["sha256"].lower():
            raise ValueError("audio source hash mismatch")
        ending = track.get("ending")
        if ending not in ("natural", "loop") or track.get("budget_exhausted", False):
            raise ValueError("timeout/budget exhaustion or unknown ending is not success")
        evidence = track["ending_evidence"]
        evidence_path = (root / evidence["path"]).resolve()
        if evidence_path.stat().st_size == 0:
            raise ValueError("ending evidence is empty")
        if sha(evidence_path) != evidence["sha256"].lower():
            raise ValueError("ending evidence hash mismatch")
        if ending == "loop":
            active, loops = track["active_channels"], track["loops_per_channel"]
            if (
                not isinstance(active, list)
                or not active
                or not isinstance(loops, dict)
                or len(set(active)) != len(active)
                or set(active) != set(loops)
                or any(type(v) is not int or v < 1 for v in loops.values())
            ):
                raise ValueError("loop termination must cover every active channel")
        duration = nonnegative(track["expected_duration_seconds"], "expected duration")
        tail = nonnegative(track.get("tail_seconds", 0), "tail")
        fade = nonnegative(track.get("fade_seconds", 0), "fade")
        if duration <= 0 or max(tail, fade) > duration:
            raise ValueError("invalid ending/tail duration")
        timeout = nonnegative(track.get("decode_timeout_seconds", 120), "decode timeout")
        if timeout <= 0:
            raise ValueError("decode timeout must be positive")
        stats, decoder = _decode_track_stats(path, ffmpeg, read_frames, decode_codec, timeout)
        if stats is None:
            report.update(status="unverified", problems=["complete decoder unavailable"])
            return report
        if "loop" in track:
            report["loop"] = audit_loop(path, track)
        if "volume_events_before" in track or "volume_events" in track:
            events = track["volume_events"]
            report["volume_issues"] = check_volume(events)
            if report["volume_issues"]:
                report["problems"].append("volume dispatch mismatch")
            if "volume_events_before" in track:
                before = track["volume_events_before"]
                report["volume_issues_before"] = check_volume(before)
                keys = ("tick", "channel", "kind", "level", "software_envelope")
                if [[e[k] for k in keys] for e in before] != [[e[k] for k in keys] for e in events]:
                    raise ValueError("volume command identities differ")
        tolerance = nonnegative(track.get("duration_tolerance_seconds", 1 / stats["sample_rate"]), "duration tolerance")
        if abs(stats["duration_seconds"] - duration) > tolerance + 1e-12:
            report["problems"].append("duration mismatch")
        if not stats["nonzero_samples"]:
            report["problems"].append("silent output")
        maximum = check_int(track.get("max_full_scale_samples", 0), "max_full_scale_samples", 0)
        if stats["full_scale_samples"] > maximum:
            report["problems"].append("full-scale samples require clipping review")
        report.update(
            statistics=stats,
            decoder=str(decoder),
            ending=ending,
            status="failed" if report["problems"] else "verified",
            sha256=track["sha256"],
        )
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        report["problems"].append(f"{type(e).__name__}: {e}")
    return report


def audit(
    plan_path: Path,
    ffmpeg: str | Path | None = None,
    defaults: dict[str, Any] | None = None,
    read_frames: int = 65536,
    decode_codec: str = "pcm_s16le",
    report_path: Path | None = None,
) -> dict[str, Any]:
    plan_path = Path(plan_path)
    raw = plan_path.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"))
    if (
        not isinstance(data, dict)
        or data.get("format") != "pc98-audio-validation-v1"
        or not isinstance(data.get("tracks"), list)
        or not data["tracks"]
    ):
        raise ValueError("expected nonempty pc98-audio-validation-v1 tracks")
    if any(
        not isinstance(t, dict)
        or not isinstance(t.get("path"), str)
        or not isinstance(t.get("ending_evidence"), dict)
        or not isinstance(t["ending_evidence"].get("path"), str)
        for t in data["tracks"]
    ):
        raise ValueError("expected track and ending evidence paths")
    if report_path is not None:
        inputs = (
            [plan_path]
            + [plan_path.parent / t["path"] for t in data["tracks"]]
            + [plan_path.parent / t["ending_evidence"]["path"] for t in data["tracks"]]
        )
        if Path(report_path).resolve() in {x.resolve() for x in inputs}:
            raise ValueError("report must differ from all inputs")
    names = [t["path"] for t in data["tracks"]]
    if len(names) != len(set(names)):
        raise ValueError("duplicate tracks")
    if not 1 <= read_frames <= 1048576:
        raise ValueError("read_frames must be in 1..1048576")
    if decode_codec not in ("pcm_u8", "pcm_s16le"):
        raise ValueError("unsupported PCM decoder precision")
    reports = [
        audit_track({**(defaults or {}), **t}, plan_path.parent, ffmpeg, read_frames, decode_codec)
        for t in data["tracks"]
    ]
    return {
        "format": "pc98-audio-report-v1",
        "plan_sha256": digest(raw),
        "tracks": reports,
        "ok": all(r["status"] == "verified" for r in reports),
    }


def main() -> int:
    p = ConfiguredParser(description=__doc__)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--ffmpeg", type=Path)
    p.add_argument("--read-frames", type=int, default=65536)
    p.add_argument("--decode-codec", choices=["pcm_u8", "pcm_s16le"], default="pcm_s16le")
    p.add_argument("--decode-timeout-seconds", type=float, default=120)
    p.add_argument("--duration-tolerance-seconds", type=float)
    p.add_argument("--tail-seconds", type=float, default=0)
    p.add_argument("--fade-seconds", type=float, default=0)
    p.add_argument("--max-full-scale-samples", type=int, default=0)
    a = configured_args(p, "rebuild-pc98-music", "audit_audio.py")
    try:
        defaults = {
            key: getattr(a, key)
            for key in (
                "decode_timeout_seconds",
                "duration_tolerance_seconds",
                "tail_seconds",
                "fade_seconds",
                "max_full_scale_samples",
            )
            if getattr(a, key) is not None
        }
        report = audit(a.plan, a.ffmpeg, defaults, a.read_frames, a.decode_codec, a.report)
        report["run_options"] = {"defaults": defaults, "read_frames": a.read_frames, "decode_codec": a.decode_codec}
        atomic_write(a.report, json_bytes(report))
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["ok"] else 1
    except CLI_ERRORS as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
