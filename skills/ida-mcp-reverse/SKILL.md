---
name: ida-mcp-reverse
description: Connect to an IDA Pro MCP server and perform evidence-backed binary analysis. Use when a task mentions IDA, IDA-MCP, disassembly, decompilation, unpacking, cross-references, function recovery, parser tracing, or validating a reverse-engineering hypothesis against an open IDB.
---

# IDA-MCP Reverse Engineering

## Scope and configuration

When invoked from a PC-98 localization workflow, reuse the active project scope, confirmed options, and upstream handoff notes (see [workflow and configuration guide](../pc98-runtime/USAGE.md)). When `allow_runtime_checks=false`, perform static disassembly/IDB inspection and cross-check saved captures without launching live debuggers or emulators. When used standalone on other platforms, follow the user's current task instructions directly.

Treat the open IDA database (and verified on-disk binary bytes) as the source of truth, and keep a clear address-level trail for every claim.

## Upstream connection

Connect through [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) over its stdio MCP server or the [upstream CLI](references/upstream.md). Inspect the live tool list and schemas first. This toolkit provides the analysis workflow and 16-bit address helper (`scripts/pc98_address.py`), while IDA itself, the MCP server, and project `.idb`/`.i64` files are managed separately on the host machine.

## Workflow

1. Check the available IDA-MCP tools rather than guessing tool names. Group them by purpose: database metadata, disassembly/decompilation, xrefs/callers, symbols/types, raw bytes, debugger, and IDB edits.
2. Start read-only with `list_databases` or `idamcp-hub instances list --json`. Confirm that the open input binary and database path match the target project, and pass the matching `instance_id` (or `--id` on the CLI) on every call. Re-verify the instance after any reconnect. If IDA-MCP is offline, work from hash-matched saved notes or report that live IDA access is unavailable.
3. Record the binary baseline before interpreting game logic: SHA-256 hashes, executable format (`COM`, `MZ`, `NE`, `PE`, `LE`), segments, imports/exports, entry points, overlays, high-entropy regions, and whether the IDB matches the original file on disk.
4. Anchor your trace on concrete operations—file I/O, decompression loops, opcode dispatch tables, glyph lookups, interrupt/timer hooks, or resource loaders—and follow callers, callees, and data xrefs in both directions.
5. Turn every guess into a checkable claim: record the function address, raw instruction bytes or decompiled snippet, xrefs, and exact conclusion supported by those instructions.
6. Rename symbols, apply struct types, or add IDB comments only when the user has authorized database edits, using clear names that separate confirmed behavior from tentative guesses.
7. For packed or self-modifying binaries, check for multi-stage stubs: locate each unpack loop, the jump to the original entry point, and any segment/relocation fixups, and compare dumped code against the static image before calling it unpacked.
8. Wrap up with reproducible notes: verified addresses, struct layouts, open questions, and the next concrete address or probe to inspect.
9. Save a concise session log listing the input/IDB hashes, addressing mode (`segment:offset` vs Win16 `selector:offset` vs file offset), and any authorized IDB changes.

## Practical rules

- Treat decompiler pseudocode as a convenience view, not ground truth—always verify operand widths, signedness, segment registers, far pointers, and jump tables against raw disassembly bytes.
- Never guess a file or script format from strings alone; trace the code that actually reads lengths, opcodes, terminators, and pointer tables.
- Keep confirmed instruction facts, runtime observations, and working hypotheses clearly separated in your notes.
- Keep original binaries and baseline IDBs untouched; write dumps or patched binaries to new paths.
- Stay read-only until you have confirmed the target database and permission to modify or save the IDB.

See [references/connection-and-analysis.md](references/connection-and-analysis.md) for query patterns, unpack checks, and note templates, and [references/ida-session-contract.md](references/ida-session-contract.md) when handing findings to downstream tools. Use `scripts/pc98_address.py` for 16-bit address conversions and file hash checks.
