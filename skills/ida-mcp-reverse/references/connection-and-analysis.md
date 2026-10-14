# IDA-MCP connection and analysis guide

## 1. Connect without guessing

IDA-MCP implementations expose different tool names. Inspect the callable tools first and select operations by capability, not by a memorized name.

For the standalone gateway profile, use [standalone-gateway.md](standalone-gateway.md). It distinguishes the new `11338` gateway from the older `13337` server and documents the CLI fallback when a chat still exposes old schemas.

Use the smallest read-only probe available:

- database/input path and SHA-256;
- processor, compiler model, bitness, image base, and segments;
- current address or entry point;
- one known function or a short disassembly range.

A valid response must agree with the IDB visible in IDA. An empty result may mean a bad address rather than a broken connection, so retry once with a known entry point. Do not repeatedly reconnect or restart IDA unless the user requests it.

For the standalone gateway, inspect `ready`, `lifecycle_state`, `effective_state`, `main_thread_stale`, and the instance's input/IDB paths. A healthy TCP connection does not prove the IDA main thread is ready. A backend tool error or invalid argument is not evidence that the server needs restarting. Pin `port` explicitly for multi-call investigations and recheck identity after an instance disappears or a port is reused.

If no IDA-MCP capability is present, state that the server is not callable in the current tool context. If the server is present but a request fails, retain the error text and try a smaller query. Avoid requesting plugin installation unless the user explicitly asked for an unavailable plugin.

## 2. Build a baseline

Record these before deep analysis:

| Field | Why it matters |
| --- | --- |
| input path and hash | prevents analysis of the wrong revision |
| loader/container and CPU | controls address and calling-convention interpretation |
| image base and segments | makes address citations reproducible |
| entry points and startup chain | separates loader/packer code from program logic |
| imports/interrupts/DOS APIs | exposes I/O, allocation, timing, and graphics anchors |
| overlay/end-of-file data | catches secondary payloads and resource tables |

For 16-bit x86, always note whether an address is a linear IDA address, file offset, or runtime `segment:offset`. Check near versus far calls and the assumed values of `CS`, `DS`, `ES`, and `SS`.

## 3. Query in expanding rings

For a candidate function:

1. read its disassembly and pseudocode;
2. inspect callers, callees, and data xrefs;
3. inspect the bytes and objects referenced by indexed loads;
4. find sibling functions that use the same tables or globals;
5. recover arguments, return values, state fields, and error paths;
6. rename only after multiple observations agree.

Large decompilation dumps hide evidence. Prefer short ranges and targeted xref queries. When a switch is not recovered, inspect compare/jump chains and the jump table bytes directly.

## 4. Find parsers and interpreters

Useful anchors include DOS `open/read/seek`, archive filename strings, extension comparisons, byte-at-a-time loops, indirect branches, font blitters, cursor globals, and wait/timer functions.

Recover the parser as a state machine:

```text
state + next bytes -> token length -> side effects -> next state
```

For every token family, document:

- exact byte pattern and precedence;
- parameter widths and endianness;
- whether bytes are text, expression operands, or control data;
- visible output and invisible state changes;
- cursor, timing, animation, audio, branch, and call effects;
- termination and error behavior.

Then test the model by reparsing multiple files, not only the scene that motivated the analysis.

## 5. Analyze multiple packing layers

Evidence of another layer includes a transfer into newly written memory, a second decompression loop, code that becomes valid only after execution, or an entry point that still performs loader-like work.

For each layer record:

1. entry and exit addresses;
2. input and output memory ranges;
3. compression/encryption loop and termination condition;
4. segment relocation or import fixups;
5. memory snapshot timing;
6. the next stable control-transfer target.

After dumping, create or refresh analysis on the dump and compare its startup path with the runtime trace. A valid dump must be parseable, contain stable original code, and reproduce required initialization.

## 6. Dynamic analysis

Use debugger operations only when available and in scope. Prefer breakpoints on file reads, writes to executable memory, indirect dispatch, draw/timer routines, and the transition into unpacked code. Capture registers, segment registers, a small stack window, and the relevant memory bytes.

Do not single-step indefinitely. Each breakpoint should answer a named question.

## 7. Evidence note template

```text
Hypothesis:
Static evidence:
  - address/function:
  - bytes/disassembly/pseudocode:
  - xrefs/data:
Dynamic observation:
Interpretation:
Counterexample checked:
Confidence:
Next test:
```

Keep factual names such as `read_mes_stream` separate from provisional names such as `maybe_decode_macro`.
