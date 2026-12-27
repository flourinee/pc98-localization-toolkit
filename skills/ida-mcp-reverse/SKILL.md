---
name: ida-mcp-reverse
description: Connect to an IDA Pro MCP server and perform evidence-backed binary analysis. Use when a task mentions IDA, IDA-MCP, disassembly, decompilation, unpacking, cross-references, function recovery, parser tracing, or validating a reverse-engineering hypothesis against an open IDB.
---

# IDA-MCP Reverse Engineering


## 调用契约

PC-98 调用复用上游任务范围、配置和有效交接，开工询问主要关键契约项并复用本会话已有确认，常规实现由执行者自主完成；翻译忠实可靠，打包前通过静态校验。公共约定见[执行契约](../pc98-runtime/USAGE.md)。独立使用时采用当前任务约定；用户明确的范围与关闭选项优先。

Use the IDA database as the primary source of truth and preserve an address-level evidence trail.

## Upstream connection

Use [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) through its stdio server or the [upstream CLI](references/upstream.md). Check the live tool inventory and schemas. The toolkit supplies this skill and the address helper. The server, IDA installation and project databases are managed separately.

## Approach

1. Discover the available IDA-MCP tools. Never invent tool names. Group them into database metadata, disassembly/decompilation, xrefs/callers, symbols/types, bytes/data, debugger, and mutation operations.
2. Start with the read-only `list_databases` tool or `idamcp-hub instances list --json`. Match the input and database paths to the requested project. Pass the selected `instance_id` on every database-specific MCP call, or `--id` on the corresponding CLI calls. Recheck identity after a reconnect. If the service is unavailable, use matching saved evidence or report the missing capability.
3. Establish the binary baseline before interpreting logic: hashes, file/container type, segments, imports, exports, entry points, overlays, suspicious high-entropy regions, and whether the IDB matches the on-disk file.
4. Start at externally observable anchors such as file reads, decompression loops, command dispatch, string rendering, timer/interrupt setup, or scene resource loading. Follow callers, callees, xrefs, and data structures in both directions.
5. Convert hypotheses into tests. Record function/address, relevant bytes or pseudocode, xrefs, observed state, and the conclusion that the evidence supports.
6. Rename, type, or comment the IDB only when the user authorized changes. Use conservative names that distinguish facts from hypotheses.
7. For packed programs, test for multiple layers. Locate each transition, original entry point, relocation/import repair requirement, and compare dumped code with the original IDB before declaring it unpacked.
8. Finish with reproducible findings: addresses, data layouts, unresolved questions, and the next breakpoint or experiment.
9. Save a session record containing the MCP capability inventory, input/IDB identity, address conventions, and every authorized IDB mutation.

## Analysis Rules

- Treat decompiler output as a view, not ground truth. Check disassembly and raw bytes when widths, signedness, segment registers, far pointers, or switch recovery matter.
- Do not infer a format from strings alone. Trace the code that consumes lengths, opcodes, terminators, offsets, and state.
- Separate static fact, dynamic observation, and inference in notes.
- Preserve the original file and IDB. Dump or patch to new paths.
- Keep initial checks read-only. Confirm the target database and authorization before opening a file, changing database state, saving or closing a session.
- Do not call an executable "fully unpacked" until control reaches stable original code and a fresh analysis of the dump agrees with runtime behavior.

Read [references/connection-and-analysis.md](references/connection-and-analysis.md) for connection recovery, query patterns, packing analysis, and an evidence-note template.
Read [references/ida-session-contract.md](references/ida-session-contract.md) when handing evidence to another tool or resuming analysis. Use `scripts/pc98_address.py` to convert 16-bit addresses and verify file hashes.

PC-98 项目设置 `allow_runtime_checks=false` 时执行静态分析与已有证据核对。动态结果保留原版本与环境信息。
