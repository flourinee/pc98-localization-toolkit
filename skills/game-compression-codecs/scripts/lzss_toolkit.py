#!/usr/bin/env python3
"""Parameterized LZSS toolkit: decompressor + matching compressor.

Game engines ship many LZSS variants that differ in small but fatal details.
This module parameterizes those details so one implementation covers the
family. The compressor produces streams valid for the SAME parameter set.
Archive rebuilding must additionally satisfy the native decoder, container,
and storage limits; compression ratio and buffer capacity still matter.

Token layout (12-bit position / 4-bit length, the overwhelmingly common one):
    flag byte per 8 tokens; bit set = literal, clear = match
    match = 2 bytes: lo = position & 0xFF
                     hi = (position_high_nibble << 4) | (length - len_add)
    (if len_high=True: hi = (length - len_add) << 4 | position_high_nibble)

Params:
    n            window size, power of two (default 4096)
    f            max match length (default 18)
    len_add      decoded length = lenfield + len_add (default 3)
    flags_msb    flag byte consumed MSB-first (default False = LSB-first)
    pos_mode     'abs' : match position is an absolute window index
                 'add' : start = (r + enc) & mask            (relative, no bias)
                 'sub' : start = (r - enc - bias) & mask     (relative, bias=1)
    bias         bias for 'sub' mode (default 1)
    r0           initial write position (default n - f; engines use n - f,
                 n - f - 1 or 0 — read the constant from the disassembly)
    fill         initial window fill byte (default 0; some engines use 0x20)
    len_high     length field in the HIGH nibble of byte 2 (default False)

Presets: okumura (absolute position, space fill), sub4078-space (the old
misnamed okumura profile), sub4078 (the old misnamed lz10 profile), and
abs4078 (absolute position, zero fill). This token layout is NOT Nintendo
LZ10: its header, flag polarity and match-byte layout require another adapter.

CLI:
    python lzss_toolkit.py selftest
    python lzss_toolkit.py decompress src.bin out.bin --size 921654 \
        --preset abs4078
    python lzss_toolkit.py compress   src.bin out.bin --params abs:4078:0
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, cast


@dataclass
class Params:
    n: int = 4096
    f: int = 18
    len_add: int = 3
    flags_msb: bool = False
    pos_mode: str = "sub"           # 'abs' | 'add' | 'sub'
    bias: int = 1
    r0: int | None = None                  # default: n - f
    fill: int = 0
    len_high: bool = False

    def __post_init__(self):
        if self.r0 is None:
            self.r0 = self.n - self.f
        self.validate()

    def validate(self) -> Params:
        """Validate externally selected parameters; codecs trust this contract."""
        if not 1 <= self.n <= 4096 or self.n & (self.n - 1):
            raise ValueError("12-bit positions require a power-of-two window of at most 4096 bytes")
        if self.pos_mode not in ("abs", "add", "sub"):
            raise ValueError("position mode must be abs, add or sub")
        if not 1 <= self.len_add <= self.f <= 15 + self.len_add:
            raise ValueError("invalid 4-bit length range")
        if self.r0 is None or not 0 <= self.r0 < self.n or not 0 <= self.fill <= 255:
            raise ValueError("invalid initial ring position/fill")
        return self


_SKILLS = Path(__file__).resolve().parent.parent.parent
_RUNTIME = _SKILLS / "pc98-runtime"


@cache
def _has_runtime() -> bool:
    return (_RUNTIME / "pc98_toolkit/native.py").is_file()


def _resolve(name: str) -> Callable[..., Any] | None:
    # This codec also ships on its own, without pc98-runtime.
    if not _has_runtime():
        if os.environ.get("PC98_BACKEND", "auto") not in ("python", "auto"):
            raise ValueError("standalone LZSS requires PC98_BACKEND=python or auto")
        return None
    if str(_RUNTIME) not in sys.path:
        sys.path.insert(0, str(_RUNTIME))
    from pc98_toolkit.native import resolve
    return resolve(name, _SKILLS)


def _params(p: Params, limit: int) -> tuple[int | None, ...]:
    # Very large biases are legal. Only the bits inside the window participate.
    return (p.n, min(p.f, limit + 1), min(p.len_add, limit + 1), p.r0, p.bias & (p.n - 1),
            ("abs", "add", "sub").index(p.pos_mode), p.fill, bool(p.flags_msb), bool(p.len_high))


def decompress(src: bytes, size: int, p: Params) -> bytes:
    p.validate()
    if size < 0:
        raise ValueError(f"expected {size} output bytes, decoded 0")
    fn = _resolve("lzss_decompress")
    if fn:
        return cast(bytes, fn(bytes(src), size, _params(p, size)))
    return _decompress_python(src, size, p)


def _decompress_python(src: bytes, size: int, p: Params) -> bytes:
    mask = p.n - 1
    ring = bytearray(bytes([p.fill]) * p.n)
    r = cast(int, p.r0)
    out = bytearray()
    i, L = 0, len(src)
    flagbyte = 0
    flagcnt = 0
    while len(out) < size:
        if flagcnt == 0:
            if i >= L:
                break
            flagbyte = src[i]
            i += 1
            flagcnt = 8
        if p.flags_msb:
            literal = flagbyte & 0x80
            flagbyte = (flagbyte << 1) & 0xFF
        else:
            literal = flagbyte & 1
            flagbyte >>= 1
        flagcnt -= 1

        if literal:
            if i >= L:
                break
            b = src[i]
            i += 1
            out.append(b)
            ring[r] = b
            r = (r + 1) & mask
        else:
            if i + 2 > L:
                break
            lo, hi = src[i], src[i + 1]
            i += 2
            if p.len_high:
                enc = lo | ((hi & 0x0F) << 8)
                lenfield = hi >> 4
            else:
                enc = lo | ((hi & 0xF0) << 4)
                lenfield = hi & 0x0F
            length = lenfield + p.len_add
            if p.pos_mode == "abs":
                s = enc & mask
            elif p.pos_mode == "add":
                s = (r + enc) & mask
            else:
                s = (r - enc - p.bias) & mask
            for _ in range(length):
                b = ring[(s) & mask]        # byte-by-byte: overlap is legal
                out.append(b)
                ring[r] = b
                r = (r + 1) & mask
                s += 1
                if len(out) >= size:
                    break
    if len(out) != size:
        raise ValueError(f"expected {size} output bytes, decoded {len(out)}")
    return bytes(out)


def _pack_flags(bits, msb):
    fb = 0
    if msb:
        for bit in bits:
            fb = (fb << 1) | bit
        fb <<= 8 - len(bits)
    else:
        for idx, bit in enumerate(bits):
            fb |= bit << idx
    return fb


def compress(data: bytes, p: Params) -> bytes:
    """Greedy LZSS compressor; output valid for decompress(., ., p)."""
    p.validate()
    fn = _resolve("lzss_compress")
    if fn:
        return cast(bytes, fn(bytes(data), _params(p, len(data))))
    return _compress_python(data, p)


def _compress_python(data: bytes, p: Params) -> bytes:
    mask = p.n - 1
    n_min = p.len_add
    hlen = max(3, min(n_min, 4))
    ring = bytearray(bytes([p.fill]) * p.n)
    r = cast(int, p.r0)
    table: dict[bytes, list[int]] = {}            # hash of hlen bytes -> positions
    out = bytearray()
    tokens = bytearray()
    flagbits = []
    pos, total = 0, len(data)

    def hash_add(i):
        if i + hlen <= total:
            key = bytes(data[i:i + hlen])
            lst = table.setdefault(key, [])
            lst.append(i)
            if len(lst) > 4096:
                del lst[:2048]

    while pos < total:
        best_len, best_s = 0, -1
        if pos + n_min <= total:
            key = bytes(data[pos:pos + hlen])
            for source_pos in reversed(table.get(key, ())[-64:]):
                d = pos - source_pos
                if d > p.n:
                    break
                s = (r - d) & mask
                L = 0
                while L < p.f and pos + L < total:
                    if L < d:
                        cur = ring[(s + L) & mask]
                    else:
                        cur = data[pos + L - d]  # overlap: match's own output
                    if cur != data[pos + L]:
                        break
                    L += 1
                if L > best_len:
                    best_len, best_s = L, s
                if best_len >= p.f:
                    break
        if best_len >= n_min:
            if p.pos_mode == "abs":
                enc = best_s & mask
            elif p.pos_mode == "add":
                enc = (best_s - r) & mask
            else:
                enc = (r - best_s - p.bias) & mask
            lenfield = best_len - p.len_add
            if p.len_high:
                tokens += bytes([enc & 0xFF,
                                 (lenfield << 4) | ((enc >> 8) & 0x0F)])
            else:
                tokens += bytes([enc & 0xFF,
                                 ((enc >> 8) & 0x0F) << 4 | lenfield])
            flagbits.append(0)
            start = pos
            for _ in range(best_len):           # decoder-order ring update:
                ring[r] = ring[best_s & mask]   # overlap may read bytes this
                best_s += 1                     # very match wrote earlier
                r = (r + 1) & mask
            for i in range(start, pos + best_len):
                if i != start:
                    hash_add(i)
            pos += best_len
        else:
            tokens.append(data[pos])
            ring[r] = data[pos]
            r = (r + 1) & mask
            flagbits.append(1)
            hash_add(pos)
            pos += 1
        if len(flagbits) == 8:
            out.append(_pack_flags(flagbits, p.flags_msb))
            out += tokens
            tokens = bytearray()
            flagbits = []
    if flagbits:
        out.append(_pack_flags(flagbits, p.flags_msb))
        out += tokens
    return bytes(out)


PRESETS = {
    "okumura": lambda: Params(n=4096, f=18, pos_mode="abs", r0=4078, fill=0x20),
    "sub4078-space": lambda: Params(n=4096, f=18, pos_mode="sub", bias=1,
                                      r0=4078, fill=0x20),
    "sub4078": lambda: Params(n=4096, f=18, pos_mode="sub", bias=1,
                              r0=4078, fill=0),
    "abs4078": lambda: Params(n=4096, f=18, pos_mode="abs", r0=4078, fill=0),
}


def params_from_str(s: str) -> Params:
    """'abs:4078:0' -> abs-position preset with r0=4078, fill=0."""
    parts = (s.split(":") + ["", ""])[:3]
    mode, r0, fill = parts
    return Params(pos_mode=mode,
                  r0=int(r0, 0) if r0 else None,
                  fill=int(fill, 0) if fill else 0)


def main(argv=None):
    ap = argparse.ArgumentParser(description="parameterized LZSS tool")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("decompress")
    d.add_argument("src")
    d.add_argument("dst")
    d.add_argument("--size", type=int, required=True, help="expected output size")
    d.add_argument("--params", default="sub:4078:0", help="mode:r0:fill")
    d.add_argument("--preset", choices=sorted(PRESETS))

    c = sub.add_parser("compress")
    c.add_argument("src")
    c.add_argument("dst")
    c.add_argument("--params", default="sub:4078:0", help="mode:r0:fill")
    c.add_argument("--preset", choices=sorted(PRESETS))

    sub.add_parser("selftest")

    args = ap.parse_args(argv)
    if args.cmd == "selftest":
        random.seed(1)
        sets = [(k, f()) for k, f in PRESETS.items()] + [
            ("abs-r0-0", Params(pos_mode="abs", r0=0, fill=0)),
            ("small-abs", Params(n=1024, pos_mode="abs", r0=1024 - 18)),
            ("msb", Params(pos_mode="sub", flags_msb=True)),
            ("len-high", Params(pos_mode="abs", len_high=True)),
        ]
        datas = [b"hello world " * 300,
                 bytes(random.randrange(256) for _ in range(8192)),
                 (b"\x00" * 100 + b"AB" * 40) * 30,
                 b""]
        # Independent decoder vector, not emitted by this compressor:
        # literal A at ring[0xFEE], followed by an overlapping length-3 copy.
        total, bad = 1, 0
        if decompress(bytes.fromhex("01 41 EE F0"), 4, PRESETS["okumura"]()) != b"AAAA":
            print("FAIL okumura absolute-position known vector")
            bad += 1
        for pname, p in sets:
            for di, data in enumerate(datas):
                total += 1
                try:
                    got = decompress(compress(data, p), len(data), p)
                except Exception as e:
                    print(f"FAIL {pname} data#{di}: {e}")
                    bad += 1
                    continue
                if got != data:
                    print(f"FAIL {pname} data#{di}")
                    bad += 1
        print(f"selftest: {total - bad}/{total} OK")
        return 1 if bad else 0

    if Path(args.dst).resolve() == Path(args.src).resolve():
        raise ValueError("dst must differ from src")
    p = PRESETS[args.preset]() if getattr(args, "preset", None) else \
        params_from_str(args.params)
    data = Path(args.src).read_bytes()
    if args.cmd == "decompress":
        out = decompress(data, args.size, p)
    else:
        out = compress(data, p)
    Path(args.dst).write_bytes(out)
    print(f"{len(data)} -> {len(out)} bytes "
          f"({p.pos_mode}, r0={p.r0}, fill={p.fill})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(1)
