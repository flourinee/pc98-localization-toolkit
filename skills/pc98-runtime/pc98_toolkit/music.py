# SPDX-License-Identifier: GPL-2.0-only
"""Driver-independent loop planning, PCM playback and volume dispatch."""

from __future__ import annotations

import struct
import wave
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
from math import isfinite, lcm
from pathlib import Path
from typing import Any

from .io import atomic_write


def _count(value: Any, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"expected integer >= {minimum}")
    return value


@dataclass(frozen=True)
class Loop:
    """Half-open interval, in ticks before conversion and frames afterwards."""

    start: int
    end_exclusive: int

    def __post_init__(self) -> None:
        _count(self.end_exclusive, _count(self.start) + 1)

    @property
    def length(self) -> int:
        return self.end_exclusive - self.start

    def position(self, elapsed: int, frames: int, passes: int | None = None) -> int:
        """Map continuous media time to a source frame. frames denotes EOF."""
        _count(elapsed)
        _count(frames, self.end_exclusive)
        if passes is not None:
            last = self.start + (_count(passes, 1) - 1) * self.length
            if elapsed >= last:
                return min(frames, self.start + elapsed - last)
        if elapsed < self.start:
            return elapsed
        return self.start + (elapsed - self.start) % self.length

    def queue(self, frames: int, passes: int | None = None, elapsed: int = 0) -> Iterator[tuple[int, int, bool]]:
        """Yield (start, stop, repeat_after) from a saved media position."""
        while True:
            start = self.position(elapsed, frames, passes)
            if start == frames:
                return
            repeat = passes is None or (passes > 1 and elapsed < self.start + (passes - 1) * self.length)
            stop = self.end_exclusive if repeat else frames
            yield start, stop, repeat
            if not repeat:
                return
            elapsed += stop - start


def common_loop(channels: Mapping[str, Sequence[int]], end_tick: int | None = None) -> Loop:
    """Each channel supplies (intro ticks, period ticks). Preserve phase offsets."""
    if not channels:
        raise ValueError("no active channels")
    intro, period = 0, 1
    for first, size in channels.values():
        intro = max(intro, _count(first))
        period = lcm(period, _count(size, 1))
    end = intro + period if end_tick is None else _count(end_tick, intro + period)
    return Loop(end - period, end)


def frame_loop(ticks: Loop, rate: int, timers: Sequence[Sequence[float]]) -> Loop:
    """Apply (tick, seconds per tick) changes before that tick's fractional carry."""
    _count(rate, 1)
    if ticks.end_exclusive > 10_000_000:
        raise ValueError("timer replay tick budget exceeded")
    previous = -1
    changes: dict[int, float] = {}
    for tick, seconds in timers:
        index = _count(tick, previous + 1)
        if index >= ticks.end_exclusive or type(seconds) not in (int, float) or not isfinite(seconds) or seconds <= 0:
            raise ValueError("invalid timer change")
        changes[index] = seconds
        previous = index
    if 0 not in changes:
        raise ValueError("missing initial timer")
    total = start = 0
    step = carry = 0.0
    for index in range(ticks.end_exclusive):
        if index == ticks.start:
            start = total
        if index in changes:
            step = changes[index] * rate
        carry += step
        count = int(carry)
        carry -= count
        total += count
    return Loop(start, total)


def _samples(frame: bytes, width: int) -> list[int]:
    return [int.from_bytes(frame[i : i + width], "little", signed=width != 1) for i in range(0, len(frame), width)]


def smooth_repeat(pcm: bytes, loop: Loop, channels: int, width: int, blend: int = 512) -> bytes:
    """Return a repeat-only PCM copy. Always queue the original for the last pass."""
    stride = _count(channels, 1) * _count(width, 1)
    if width > 4 or len(pcm) % stride or loop.end_exclusive * stride > len(pcm):
        raise ValueError("invalid PCM size")
    size = min(_count(blend), loop.start, loop.length)
    if not size:
        return pcm
    result = bytearray(pcm)
    for i in range(size):
        a = (loop.end_exclusive - size + i) * stride
        b = (loop.start - size + i) * stride
        left, right = _samples(pcm[a : a + stride], width), _samples(pcm[b : b + stride], width)
        for channel, (x, y) in enumerate(zip(left, right, strict=True)):
            value = round(x + (y - x) * (i + 1) / size)
            offset = a + channel * width
            result[offset : offset + width] = value.to_bytes(width, "little", signed=width != 1)
    return bytes(result)


def _chunks(data: bytes) -> Iterator[tuple[bytes, int, int]]:
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE" or int.from_bytes(data[4:8], "little") != len(data) - 8:
        raise ValueError("invalid WAV container")
    offset = 12
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("truncated chunk header")
        name, size = struct.unpack_from("<4sI", data, offset)
        end = offset + 8 + size
        if end > len(data):
            raise ValueError("truncated WAV chunk")
        yield name, offset + 8, end
        offset = end + size % 2


def _read_loop(data: bytes, frames: int, stride: int) -> Loop | None:
    result = None
    found_pcm = False
    for name, start, end in _chunks(data):
        if name == b"data":
            if found_pcm or not frames or end - start != frames * stride:
                raise ValueError("expected one nonempty, frame-aligned PCM chunk")
            found_pcm = True
        if name != b"smpl":
            continue
        if result is not None or end - start < 60:
            raise ValueError("duplicate or truncated smpl")
        count, extra, _, mode, first, last, fraction, plays = struct.unpack_from("<8I", data, start + 28)
        if count != 1 or extra != end - start - 60 or mode or fraction or plays or last >= frames:
            raise ValueError("expected one whole-frame forward infinite smpl loop")
        result = Loop(first, last + 1)
    if not found_pcm:
        raise ValueError("missing PCM data")
    return result


def read_loop(path: Path) -> Loop | None:
    data = path.read_bytes()
    with wave.open(BytesIO(data), "rb") as wav:
        return _read_loop(data, wav.getnframes(), wav.getnchannels() * wav.getsampwidth())


def write_loop(source: Path, destination: Path, loop: Loop | None) -> None:
    """Publish a new WAV, preserving PCM and unrelated chunks byte for byte."""
    data = source.read_bytes()
    with wave.open(BytesIO(data), "rb") as wav:
        rate, frames = wav.getframerate(), wav.getnframes()
        stride = wav.getnchannels() * wav.getsampwidth()
    existing = _read_loop(data, frames, stride)
    if loop is not None:
        _count(frames, loop.end_exclusive)
    if existing != loop:
        output = bytearray(data[:12])
        for name, start, end in _chunks(data):
            if name != b"smpl":
                output.extend(data[start - 8 : end + end % 2])
        if loop is not None:
            if len(output) % 2:
                output.append(0)
            output.extend(
                struct.pack(
                    "<4s16I",
                    b"smpl",
                    60,
                    0,
                    0,
                    round(1e9 / rate),
                    60,
                    0,
                    0,
                    0,
                    1,
                    0,
                    0,
                    0,
                    loop.start,
                    loop.end_exclusive - 1,
                    0,
                    0,
                )
            )
        struct.pack_into("<I", output, 4, len(output) - 8)
        data = bytes(output)
    if destination.resolve() == source.resolve():
        raise ValueError("loop output overlaps source")
    atomic_write(destination, data)


def audit_loop(path: Path, track: dict[str, Any]) -> dict[str, Any] | None:
    """Check explicit replay evidence against the original WAV, never a transcoded copy."""
    loop = read_loop(path)
    spec = track["loop"]
    if track["ending"] == "natural":
        if spec is not None or loop is not None:
            raise ValueError("natural ending conflicts with loop metadata")
        return None
    if not isinstance(spec, dict) or loop != Loop(spec["start"], spec["end_exclusive"]) or loop is None:
        raise ValueError("missing or mismatched smpl loop")
    with wave.open(str(path), "rb") as wav:
        rate, width = wav.getframerate(), wav.getsampwidth()
        tail = wav.getnframes() - loop.end_exclusive
        if round(track.get("tail_seconds", 0) * rate) != tail:
            raise ValueError("release tail duration mismatch")
        wav.setpos(loop.end_exclusive - 1)
        last = _samples(wav.readframes(1), width)
        wav.setpos(loop.start)
        first = _samples(wav.readframes(1), width)
    result: dict[str, Any] = dict(
        intro_frames=loop.start,
        loop_frames=loop.length,
        tail_frames=tail,
        seam_delta=[b - a for a, b in zip(last, first, strict=True)],
        timing="unverified",
    )
    if "channel_intro_period_ticks" in spec or "loop_ticks" in spec or "timers" in spec:
        channels = spec["channel_intro_period_ticks"]
        if set(channels) != set(track["active_channels"]):
            raise ValueError("incomplete channel timing")
        ticks = Loop(*spec["loop_ticks"])
        period = common_loop(channels)
        if ticks.start < period.start or ticks.length % period.length:
            raise ValueError("loop does not cover whole periods after all intros")
        result["timing"] = "periods"
        if "timers" in spec:
            if frame_loop(ticks, rate, spec["timers"]) != loop:
                raise ValueError("timer replay differs from smpl")
            result["timing"] = "periods_and_frames"
    return result


def volume_update(level: int, kind: str, software_envelope: bool) -> tuple[int, bool]:
    """Return (new logical level, write immediately) for an envelope-owned SSG profile."""
    if kind not in ("ssg", "fm") or type(software_envelope) is not bool:
        raise ValueError("unknown channel or envelope state")
    return _count(level), not (kind == "ssg" and software_envelope)


def check_volume(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare observed immediate writes with dispatch policy at logical volume commands."""
    if not isinstance(events, list) or not events:
        raise ValueError("expected volume command evidence")
    issues = []
    for event in events:
        tick = _count(event["tick"])
        if not isinstance(event["channel"], str) or not event["channel"]:
            raise ValueError("expected channel identity")
        _, immediate = volume_update(event["level"], event["kind"], event["software_envelope"])
        writes = event["writes"]
        if not isinstance(writes, list) or any(_count(v) > 255 for v in writes):
            raise ValueError("invalid register writes")
        if bool(writes) != immediate:
            issues.append(
                dict(
                    tick=tick,
                    channel=event["channel"],
                    expected_immediate=immediate,
                    writes=writes,
                    unexpected_zero=not immediate and 0 in writes,
                )
            )
    return issues
