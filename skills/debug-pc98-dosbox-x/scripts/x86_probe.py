#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute bounded, explicitly modelled 16-bit paths without invoking host DOS/Win16 services."""

from __future__ import annotations

import json
import struct
import sys
from importlib import import_module
from pathlib import Path
from typing import Any

SKILLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILLS / "pc98-runtime"))
sys.path.insert(0, str(SKILLS / "build-pc98-ne-toolchain/scripts"))
from ne_audit import audit_relocations
from ne_format import NEImage, identify, span
from pc98_toolkit.binary import check_int, u16le
from pc98_toolkit.io import atomic_json, digest, protect_inputs
from pc98_toolkit.music import check_volume, volume_update
from pc98_toolkit.options import ConfiguredParser, configured_args

FORMAT = "pc98-x86-probe-v1"
GENERAL = ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp")
PSP = 0x1000
BLOCK = 65536
GDT = 4096


def require(value, message):
    if not value:
        raise ValueError(message)


def word(n):
    return check_int(n, "word", 0, 65535)


def dos_load(data, kind):
    """Place a COM or a relocated MZ load module after a synthetic PSP."""
    regs = dict(ds=PSP, es=PSP, ss=PSP, cs=PSP, ip=256, sp=65534)
    if kind == "com":
        require(0 < len(data) <= 65278, "COM outside PSP/stack bounds")
        body = data
    else:
        require(identify(data)["kind"] == "dos-mz", "expected a DOS MZ executable")
        last, blocks, count, paragraphs, extra, _, ss, sp, _, ip, cs, table, overlay = struct.unpack(
            "<13H", span(data, 2, 26)
        )
        size = blocks * 512 - ((-last) % 512)
        start = paragraphs * 16
        require(0 <= last < 512 and 28 <= start < size <= len(data) and not overlay, "invalid DOS MZ extent")
        require(not count or (table >= 28 and table + count * 4 <= start), "MZ relocation table exceeds header")
        body = bytearray(data[start:size])
        base = PSP + 16
        for n in range(count):
            offset, segment = struct.unpack_from("<HH", data, table + 4 * n)
            pos = offset + segment * 16
            require(pos + 2 <= len(body), "MZ relocation exceeds module")
            struct.pack_into("<H", body, pos, (u16le(body, pos) + base) & 65535)
        require(len(body) + extra * 16 <= 0xA0000 - base * 16, "MZ exceeds conventional memory")
        require(
            cs * 16 + ip < len(body) and (base + ss) * 16 + (sp or BLOCK) <= 0xA0000, "MZ entry or stack out of bounds"
        )
        regs.update(cs=base + cs, ss=base + ss, ip=ip, sp=sp)
    return regs, [(PSP * 16, b"\xcd\x20"), (PSP * 16 + 256, bytes(body))], {}


def descriptor(base, code):
    # Present, ring zero, 16-bit code or writable data, byte-granular 64 KiB.
    check_int(base, "segment base", 0, (1 << 32) - BLOCK)
    return struct.pack("<HHBBBB", 65535, base & 65535, (base >> 16) & 255, 0x9B if code else 0x93, 0, base >> 24)


def ne_load(data, entry, imports):
    """Map verified segments to independent GDT selectors and expand source chains."""
    image = NEImage(data)
    audit = audit_relocations(image)
    require(audit["ok"] and 0 < len(image.segments) < 255, "unsupported NE layout or relocations")
    h = image.header
    n, ip = entry or (h["initial_cs_segment"], h["initial_ip"])
    require(1 <= n <= len(image.segments), "invalid entry segment")
    code = image.segments[n - 1]
    require(
        code["file_offset"] is not None and not code["flags"] & 1 and ip < code["declared_bytes"],
        "entry outside backed code",
    )
    stack = len(image.segments) + 1
    stubs = stack + 1
    require(
        all(
            i == 0 or (i <= len(image.segments) and image.segments[i - 1]["flags"] & 1)
            for i in (h["initial_ss_segment"], h["auto_data_segment"])
        ),
        "invalid NE data/stack segment",
    )
    ss = h["initial_ss_segment"] or stack
    ds = h["auto_data_segment"] or ss
    regs = dict(cs=n * 8, ip=ip, ss=ss * 8, sp=h["initial_sp"] or 0xFFFE, ds=ds * 8, es=ds * 8)
    table = bytearray(8)
    payloads = {}
    for seg in image.segments:
        base = seg["segment"] * BLOCK
        table.extend(descriptor(base, not seg["flags"] & 1))
        if seg["file_offset"] is not None:
            payloads[seg["segment"]] = bytearray(span(data, seg["file_offset"], seg["declared_bytes"]))
    table.extend(descriptor(stack * BLOCK, False))
    table.extend(descriptor(stubs * BLOCK, True))
    calls = {}
    body = bytearray()
    for site in audit["sites"]:
        target, kind = site["target"], site["source_type"]
        require(not site["additive"] and kind in (2, 3, 5), "unsupported NE fixup width or additive site")
        if "segment" in target:
            selector, offset = target["segment"] * 8, target["offset"] or 0
        else:
            require(kind == 3 and target["kind"] == "import-ordinal", "only far ordinal import stubs are supported")
            key = bytes.fromhex(target["module_raw_hex"]).decode("ascii") + "#" + str(target["ordinal"])
            require(key in imports and len(body) + 6 <= BLOCK, "missing or oversized service table: " + key)
            selector, offset = stubs * 8, len(body)
            calls[stubs * BLOCK + offset] = key
            ax, pop = imports[key]
            body.extend(struct.pack("<BHBH", 0xB8, ax, 0xCA, pop))
        at = site["source_offset"]
        value = {2: (selector,), 3: (offset, selector), 5: (offset,)}[kind]
        struct.pack_into("<" + "H" * len(value), payloads[site["segment"]], at, *value)
    regions = [(seg * BLOCK, bytes(buf)) for seg, buf in payloads.items()]
    return regs, [(GDT, bytes(table)), *regions, (stubs * BLOCK, bytes(body))], calls


class PortTrace:
    """A deterministic test bus. No access to the host machine or external devices."""

    def __init__(self, plan, watch):
        clock = plan.get("clock", {})
        require(isinstance(clock, dict) and set(clock) <= {"start", "step", "hz"}, "invalid clock")
        self.clock = {
            k: check_int(clock.get(k, default), k, lower, 0xFFFFFFFF)
            for k, default, lower in (("start", 0, 0), ("step", 1, 1), ("hz", 1000, 1))
        }
        ports = plan.get("ports", {})
        require(isinstance(ports, dict), "invalid port table")
        self.ports: dict[int, tuple[int, Any, int | None]] = {}
        self.last = {}
        for name, p in ports.items():
            address = word(int(name, 0))
            require(
                address not in self.ports and isinstance(p, dict) and set(p) <= {"bits", "reads", "selector"},
                "duplicate or invalid port",
            )
            bits = p.get("bits")
            require(type(bits) is int and bits in (8, 16), "port width must be 8 or 16")
            sequence = p.get("reads", [])
            require(sequence == "clock" or isinstance(sequence, list), "invalid input sequence")
            values = (
                None
                if sequence == "clock"
                else iter([check_int(v, "port input", 0, (1 << bits) - 1) for v in sequence])
            )
            self.ports[address] = (bits, values, word(p["selector"]) if "selector" in p else None)
        for port, (_, _, selector) in self.ports.items():
            require(selector is None or selector in self.ports and port != selector, "unknown register selector")
        self.windows = plan.get("volume_windows", [])
        require(isinstance(self.windows, list) and len(self.windows) <= 256, "expected at most 256 volume windows")
        for window in self.windows:
            require(
                isinstance(window, dict)
                and set(window)
                == {"start", "end", "channel", "kind", "software_envelope", "level", "port", "register"},
                "invalid volume command window",
            )
            require(
                window["start"] in watch.values()
                and window["end"] in watch.values()
                and window["start"] != window["end"],
                "unknown or identical watch markers",
            )
            port = word(window["port"])
            require(
                port in self.ports and self.ports[port][0] == 8 and self.ports[port][2] is not None,
                "volume command requires an indexed 8-bit data port",
            )
            word(window["register"])
            require(isinstance(window["channel"], str) and window["channel"], "invalid volume channel")
            volume_update(window["level"], window["kind"], window["software_envelope"])

    def tick(self, instruction):
        return self.clock["start"] + (instruction - 1) * self.clock["step"]

    def access(self, port, size, tick, value=None):
        require(port in self.ports and size * 8 == self.ports[port][0], f"undeclared I/O or width at {port:#x}")
        bits, queue, selector = self.ports[port]
        if value is None:
            value = tick % (1 << bits) if queue is None else next(queue, None)
            require(value is not None, f"input sequence exhausted at {port:#x}")
        else:
            self.last[port] = value
        require(selector is None or selector in self.last, f"missing register selection for {port:#x}")
        return dict(port=port, bits=bits, value=value, register=self.last.get(selector))

    def summarize(self, events):
        commands: list[dict[str, Any]] = []
        for window in self.windows:
            open_command = None
            before = len(commands)
            for event in events:
                if event["kind"] == "state" and event["name"] == window["start"]:
                    require(open_command is None, "overlapping volume windows")
                    open_command = dict(
                        tick=event["tick"],
                        writes=[],
                        **{key: window[key] for key in ("channel", "kind", "level", "software_envelope")},
                    )
                elif event["kind"] == "state" and event["name"] == window["end"]:
                    if open_command is None:
                        raise ValueError("volume window ends without start")
                    commands.append(open_command)
                    open_command = None
                elif open_command is not None and event["kind"] == "port" and event["name"] == "out":
                    io = event["parameters"]
                    if io["port"] == window["port"] and io["register"] == window["register"]:
                        open_command["writes"].append(io["value"])
            require(open_command is None and len(commands) > before, "missing or incomplete volume window")
        commands.sort(key=lambda row: row["tick"])
        return commands, check_volume(commands) if commands else []


def load(data, plan):
    keys = {
        "format",
        "kind",
        "source_sha256",
        "entry",
        "registers",
        "imports",
        "interrupts",
        "max_steps",
        "timeout_ms",
        "watch",
        "expect",
        "memory",
        "ports",
        "clock",
        "volume_windows",
    }
    require(isinstance(plan, dict) and set(plan) <= keys and plan.get("format") == FORMAT, "invalid probe plan")
    require(plan.get("source_sha256") == digest(data), "probe input hash mismatch")
    kind = plan.get("kind")
    require(kind in ("com", "mz", "ne"), "kind must be com, mz or ne")
    steps = check_int(plan.get("max_steps", 10000), "max_steps", 1, 1000000)
    timeout = check_int(plan.get("timeout_ms", 1000), "timeout_ms", 1, 30000)
    entry = plan.get("entry")
    if entry is not None:
        require(isinstance(entry, list) and len(entry) == 2, "invalid entry")
        entry = [word(i) for i in entry]
    for name in ("registers", "expect", "interrupts", "imports", "watch"):
        require(isinstance(plan.get(name, {}), dict), "expected object: " + name)
    for name in ("registers", "expect"):
        for key, value in plan.get(name, {}).items():
            require(key in GENERAL, "expected a 16-bit general register")
            word(value)
    for name, pair in plan.get("imports", {}).items():
        require(isinstance(pair, list) and len(pair) == 2 and word(pair[1]) % 2 == 0, "invalid import response")
        word(pair[0])
    for key, value in plan.get("interrupts", {}).items():
        require(str(check_int(int(key), "interrupt", 0, 255)) == key, "interrupt key must be canonical decimal")
        word(value)
    if kind == "ne":
        regs, regions, calls = ne_load(data, entry, plan.get("imports", {}))
        # The final stub region reserves a full block even if no service was linked.
        limit = regions[-1][0] + BLOCK
        require(all(start + len(buf) <= limit for start, buf in regions), "NE loader region exceeds memory")
    else:
        require(not plan.get("imports"), "imports require a Win16 NE image")
        regs, regions, calls = dos_load(data, kind)
        limit = 0x100000
        if entry is not None:
            regs["cs"], regs["ip"] = entry
            require(regs["cs"] * 16 + regs["ip"] < limit, "real-mode entry out of bounds")
    regs.update(plan.get("registers", {}))
    watch = {}
    for key, label in plan.get("watch", {}).items():
        address = check_int(int(key, 0), "watch address", 0, limit - 1)
        require(isinstance(label, str) and label and address not in watch, "duplicate or unnamed watch address")
        watch[address] = label
    memory = plan.get("memory", {})
    require(isinstance(memory, dict), "expected memory object")
    for key, text in memory.items():
        address = check_int(int(key, 0), "memory address", 0, limit - 1)
        require(isinstance(text, str), "memory must be hex text")
        buf = bytes.fromhex(text)
        require(
            buf
            and address + len(buf) <= limit
            and all(address + len(buf) <= start or address >= start + len(other) for start, other in regions),
            "initial memory overlaps a loader region or exceeds memory",
        )
        regions.append((address, buf))
    return regs, regions, calls, limit, watch, steps, timeout, PortTrace(plan, watch)


def _init_unicorn(regs, regions, limit, protected):
    try:
        uc = import_module("unicorn")
        x86 = import_module("unicorn.x86_const")
    except ImportError as exc:
        raise ValueError("x86 probing requires the optional unicorn package") from exc
    cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32 if protected else uc.UC_MODE_16)
    cpu.mem_map(0, limit)
    for address, payload in regions:
        if payload:
            cpu.mem_write(address, payload)
    if protected:
        cpu.reg_write(x86.UC_X86_REG_GDTR, (0, GDT, len(regions[0][1]) - 1, 0))
        cpu.reg_write(x86.UC_X86_REG_CR0, cpu.reg_read(x86.UC_X86_REG_CR0) | 1)
    for key, value in regs.items():
        cpu.reg_write(getattr(x86, "UC_X86_REG_" + key.upper()), value)
    return uc, x86, cpu


def execute(data, plan):
    regs, regions, calls, limit, watch, steps, timeout, bus = load(data, plan)
    protected = plan["kind"] == "ne"
    uc, x86, cpu = _init_unicorn(regs, regions, limit, protected)
    events: list[dict[str, Any]] = []
    count = current = 0
    status = "instruction_limit"

    def registers():
        return {name: cpu.reg_read(getattr(x86, "UC_X86_REG_" + name.upper())) for name in GENERAL}

    def event(kind, name, address, parameters=None):
        cs = cpu.reg_read(x86.UC_X86_REG_CS)
        base = (cs >> 3) * BLOCK if protected else cs * 16
        events.append(
            dict(
                index=len(events),
                kind=kind,
                name=name,
                runtime_address=address,
                runtime_cs=cs,
                runtime_ip=address - base,
                parameters=parameters or registers(),
                tick=bus.tick(count),
            )
        )
        if len(events) >= 4096:
            stop("event_limit")

    def stop(reason):
        nonlocal status
        status = "event_limit" if len(events) >= 4096 else reason
        cpu.emu_stop()

    def instruction(machine, address, size, opaque):
        nonlocal count, current
        current = address
        count += 1
        if address in watch:
            event("state", watch[address], address)
        if address in calls:
            event("call", calls[address], address)
        if cpu.mem_read(address, 1)[0] == 0xF4:
            stop("halted")

    def interrupt(machine, number, opaque):
        event("interrupt", f"int-{number:02x}", current)
        if not protected and (number == 0x20 or (number == 0x21 and cpu.reg_read(x86.UC_X86_REG_AH) == 0x4C)):
            stop("dos_exit")
        elif str(number) in plan.get("interrupts", {}):
            cpu.reg_write(x86.UC_X86_REG_AX, plan["interrupts"][str(number)])
        else:
            stop("unhandled_interrupt")

    def read_port(machine, port, size, opaque):
        sample = bus.access(port, size, bus.tick(count))
        event("port", "in", current, sample)
        return sample["value"]

    def write_port(machine, port, size, value, opaque):
        event("port", "out", current, bus.access(port, size, bus.tick(count), value))

    cpu.hook_add(uc.UC_HOOK_INSN, read_port, None, 1, 0, x86.UC_X86_INS_IN)
    cpu.hook_add(uc.UC_HOOK_INSN, write_port, None, 1, 0, x86.UC_X86_INS_OUT)
    cpu.hook_add(uc.UC_HOOK_CODE, instruction)
    cpu.hook_add(uc.UC_HOOK_INTR, interrupt)
    start = regs["ip"] if protected else regs["cs"] * 16 + regs["ip"]
    try:
        cpu.emu_start(start, 0xFFFFFFFF, count=steps, timeout=timeout * 1000)
    except uc.UcError as exc:
        raise ValueError(f"Unicorn execution failed: {exc}") from exc
    if cpu.query(uc.UC_QUERY_TIMEOUT):
        status = "timeout"
    commands, issues = bus.summarize(events)
    final = registers()
    differences = {k: {"expected": v, "actual": final[k]} for k, v in plan.get("expect", {}).items() if final[k] != v}
    return dict(
        format="pc98-engine-event-trace-v1",
        execution="unicorn-x86",
        status=status,
        events=events,
        initial=regs,
        registers=final,
        mismatches=differences,
        steps=count,
        source_sha256=digest(data),
        clock=bus.clock,
        volume_events=commands,
        volume_issues=issues,
        budget_exhausted=status in ("instruction_limit", "event_limit", "timeout"),
        ok=status in ("halted", "dos_exit") and not differences and not issues,
    )


def main():
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = configured_args(parser, "debug-pc98-dosbox-x", "x86_probe.py")
    try:
        protect_inputs(args.output, (args.plan, args.input))
        require(max(args.input.stat().st_size, args.plan.stat().st_size) <= 67108864, "input larger than 64 MiB")
        data, raw = args.input.read_bytes(), args.plan.read_bytes()
        plan = json.loads(raw.decode("utf-8-sig"))
        if args.check:
            regs, *_ = load(data, plan)
            report = dict(format="pc98-x86-preflight-v1", initial=regs, ok=True, source_sha256=digest(data))
        else:
            require(args.pc98_options.get("allow_runtime_checks", True), "allow_runtime_checks=false")
            report = execute(data, plan)
        report.update(plan_sha256=digest(raw))
        atomic_json(args.output, report)
        print(json.dumps({"ok": report["ok"], "output": str(args.output)}, ensure_ascii=False))
        return 0 if report["ok"] else 1
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
