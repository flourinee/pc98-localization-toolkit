---
name: ida-mcp-reverse
description: Connect to an IDA Pro MCP server and perform evidence-backed binary analysis. Use when a task mentions IDA, IDA-MCP, disassembly, decompilation, unpacking, cross-references, function recovery, parser tracing, or validating a reverse-engineering hypothesis against an open IDB.
---

# IDA-MCP Reverse Engineering

1. Start read-only. Inspect the live tool schemas and use `list_databases` or `idamcp-hub instances list --json` to match the input file and database. Pass the selected instance ID on every call and recheck after reconnecting.
2. Record the executable and database hashes, format, segments, overlays and entry points. Keep the originals untouched. If the server is offline, identify any saved evidence by hash.
3. Follow a real operation such as a file read, opcode dispatch or glyph lookup. Verify operand widths, signedness, address modes, far pointers and jump tables against instruction bytes. Use `scripts/pc98_address.py` for 16-bit addresses.
4. Record addresses, raw bytes, cross-references and remaining questions. Separate observed behavior from hypotheses. Only change or save a database with explicit permission.
5. For PC-98 work, reuse the [project settings](../pc98-runtime/USAGE.md). With runtime checks disabled, use static analysis and existing captures only.

See [connection and analysis](references/connection-and-analysis.md) for tracing and unpacking, [upstream CLI](references/upstream.md) for setup, and [session handoff](references/ida-session-contract.md) for recording results.
