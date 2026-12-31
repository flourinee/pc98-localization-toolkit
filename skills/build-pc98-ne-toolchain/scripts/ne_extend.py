#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Append one bounded 16-bit segment revision and emit a replayable NE patch manifest."""

from __future__ import annotations

import json
import struct
import tempfile
from pathlib import Path

from ne_audit import MANIFEST_FORMAT, audit_patch, audit_relocations
from ne_format import NEError, NEImage, sha, span
from ne_tool import bounded_read
from pc98_toolkit.io import json_bytes, protect_inputs, publish_directory
from pc98_toolkit.options import ConfiguredParser, configured_args

FORMAT = "pc98-ne-extension-v1"
REGISTERS = ("ax", "cx", "dx", "bx", "sp", "bp", "si", "di")
SIMPLE = {"nop": 0x90, "ret": 0xC3, "retf": 0xCB, "pushf": 0x9C, "popf": 0x9D}


def check(condition, reason):
    if not condition:
        raise NEError(reason)


def word(value):
    check(type(value) is int and 0 <= value <= 65535, "expected an unsigned 16-bit integer")
    return value


def near(op, at, target):
    # 16-bit IP wraps inside the same segment.
    return struct.pack("<BH", 0xE8 if op == "call" else 0xE9, (word(target) - at - 3) & 0xFFFF)


def assemble(operations, origin, segment, image, data_only):
    """A small declarative assembler. Only an explicitly imported ordinal can add an import site."""
    check(isinstance(operations, list) and operations, "expected a nonempty operation list")
    code = bytearray()
    records, changes, destinations = [], [], []
    for instruction in operations:
        check(
            isinstance(instruction, list) and instruction and isinstance(instruction[0], str),
            "expected [mnemonic, operands...]",
        )
        op, *args = instruction
        at = origin + len(code)
        check(not data_only or op in ("hex", "ptr_far"), "data segments accept only bytes and far pointers")
        if op == "hex" and len(args) == 1 and isinstance(args[0], str):
            raw = bytes.fromhex(args[0])
            check(raw, "empty byte sequence")
            code.extend(raw)
        elif op in SIMPLE and not args:
            code.append(SIMPLE[op])
        elif op == "mov" and len(args) == 2 and args[0] in REGISTERS:
            code.extend(struct.pack("<BH", 0xB8 + REGISTERS.index(args[0]), word(args[1])))
        elif op in ("call", "jmp") and len(args) == 1:
            code.extend(near(op, at, args[0]))
            destinations.append(args[0])
        elif op in ("call_far", "call_import", "ptr_far") and len(args) == 2:
            number, offset = map(word, args)
            if op == "call_import":
                check(1 <= number <= len(image.modules) and offset, "unknown module or zero import ordinal")
                target = dict(
                    kind="import-ordinal", module_raw_hex=image.modules[number - 1]["raw_hex"], ordinal=offset
                )
                flags = 1
            else:
                check(1 <= number <= min(254, len(image.segments)), "unknown internal segment")
                other = image.segments[number - 1]
                check(
                    other["file_offset"] is not None and (op == "ptr_far" or not other["flags"] & 1),
                    "far call needs backed code and pointer needs a backed target",
                )
                if number == segment:
                    destinations.append(offset)
                else:
                    check(offset < other["declared_bytes"], "far operand exceeds target segment")
                target = dict(kind="internal-segment", segment=number, offset=offset)
                flags = 0
            if op != "ptr_far":
                code.append(0x9A)
            source = word(origin + len(code))
            code.extend(b"\xff\xff\0\0")
            records.append(struct.pack("<BBHHH", 3, flags, source, number, offset))
            changes.append(
                dict(
                    segment=segment,
                    source_offset=source,
                    before=None,
                    reason=op,
                    after=dict(source_type=3, additive=False, target=target, addend_hex=None),
                )
            )
        else:
            raise NEError("unsupported operation or operands: " + op)
        check(origin + len(code) <= 65536, "segment exceeds 64 KiB")
    check(all(n < origin + len(code) for n in destinations), "near or local far target exceeds segment")
    return code, records, changes


def extend(data, plan):
    """Leave all old physical payloads intact. Only one NE segment row points to the new copy."""
    required = {"format", "source_sha256", "segment", "operations", "reason"}
    check(
        isinstance(plan, dict) and required <= plan.keys() <= required | {"hook"} and plan["format"] == FORMAT,
        "invalid extension plan",
    )
    check(plan["source_sha256"] == sha(data), "extension source hash mismatch")
    reason = plan["reason"]
    check(isinstance(reason, str) and reason.strip(), "supply a reason for this extension")
    image = NEImage(data)
    original = audit_relocations(image)
    check(original["ok"] and not image.header["checksum"], "unverified layout, fixups or nonzero NE checksum")
    n = word(plan["segment"])
    check(1 <= n <= len(image.segments), "unknown segment")
    seg = image.segments[n - 1]
    header = image.header
    check(
        seg["file_offset"] is not None and n not in (header["auto_data_segment"], header["initial_ss_segment"]),
        "cannot extend an unbacked, automatic-data or stack segment",
    )
    data_only = bool(seg["flags"] & 1)
    payload = bytearray(span(data, seg["file_offset"], seg["declared_bytes"]))
    origin = max(len(payload), seg["minimum_allocation"])
    code, records, changes = assemble(plan["operations"], origin, n, image, data_only)
    if "hook" in plan:
        hook = plan["hook"]
        check(
            not data_only
            and isinstance(hook, dict)
            and set(hook) == {"offset", "op", "before_hex"}
            and hook["op"] in ("call", "jmp")
            and isinstance(hook["before_hex"], str),
            "invalid hook",
        )
        at, expected = word(hook["offset"]), bytes.fromhex(hook["before_hex"])
        check(len(expected) >= 3 and payload[at : at + len(expected)] == expected, "hook preimage mismatch")
        for site in original["sites"]:
            start = site["source_offset"]
            check(
                site["segment"] != n or start + max(2, site["width"]) <= at or start >= at + len(expected),
                "hook overlaps a relocation",
            )
        payload[at : at + len(expected)] = near(hook["op"], at, origin) + b"\x90" * (len(expected) - 3)
    payload.extend(bytes(origin - len(payload)))
    payload.extend(code)
    shift = header["segment_alignment_shift_raw"] or 9
    sector = word((len(data) + (1 << shift) - 1) >> shift)
    flags = seg["flags"] | (0x100 if records else 0)
    size = len(payload) & 65535
    row = image.relative(header["segment_table_offset"] + 8 * (n - 1), 8)
    patched = bytearray(data)
    struct.pack_into("<4H", patched, row, sector, size, flags, size)
    patched.extend(bytes((sector << shift) - len(data)))
    patched.extend(payload)
    if flags & 0x100:
        previous = seg["relocations"]
        patched.extend(struct.pack("<H", word(len(previous) + len(records))))
        patched.extend(b"".join(bytes.fromhex(r["raw_hex"]) for r in previous))
        patched.extend(b"".join(records))
    manifest = dict(
        format=MANIFEST_FORMAT,
        source_sha256=sha(data),
        patched_sha256=sha(patched),
        byte_changes=[
            dict(
                offset=row, before_hex=data[row : row + 8].hex(), after_hex=patched[row : row + 8].hex(), reason=reason
            ),
            dict(offset=len(data), before_hex="", after_hex=patched[len(data) :].hex(), reason=reason),
        ],
        relocation_changes=changes,
    )
    report = audit_patch(image, NEImage(patched), manifest)
    check(report["ok"], "NE extension failed final relocation or byte audit")
    report.update(segment=n, appended_at=origin, code_bytes=len(code), file_offset=sector << shift)
    return bytes(patched), manifest, report


def main():
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--max-file-bytes", type=int, default=67108864)
    args = configured_args(parser, "build-pc98-ne-toolchain", "ne_extend.py")
    try:
        target = args.out_dir.resolve()
        protect_inputs(target, (args.input, args.plan))
        raw = bounded_read(args.plan, args.max_file_bytes)
        result, manifest, report = extend(
            bounded_read(args.input, args.max_file_bytes), json.loads(raw.decode("utf-8-sig"))
        )
        report["plan_sha256"] = sha(raw)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            stage = Path(tmp) / "output"
            stage.mkdir()
            (stage / "extended.ne").write_bytes(result)
            (stage / "manifest.json").write_bytes(json_bytes(manifest))
            (stage / "audit.json").write_bytes(json_bytes(report))
            publish_directory(stage, target, replace=True)
        print(json.dumps({"ok": True, "segment": report["segment"], "offset": report["appended_at"]}))
        return 0
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
