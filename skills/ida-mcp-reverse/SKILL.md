---
name: ida-mcp-reverse
description: Connect to an IDA Pro MCP server and perform evidence-backed binary analysis. Use when a task mentions IDA, IDA-MCP, disassembly, decompilation, unpacking, cross-references, function recovery, parser tracing, or validating a reverse-engineering hypothesis against an open IDB.
---

# IDA-MCP Reverse Engineering


## 调用契约

PC-98 调用复用上游任务范围、配置和有效交接，开工询问主要关键契约项并复用本会话已有确认，常规实现由执行者自主完成；翻译忠实可靠，打包前通过静态校验。公共约定见[执行契约](../pc98-runtime/USAGE.md)。独立使用时采用当前任务约定；用户明确的范围与关闭选项优先。

Use the IDA database as the primary source of truth and preserve an address-level evidence trail.

## Gateway profile

This bundle documents the standalone IDA-MCP gateway API profile verified against version 0.8.1. The default example endpoint is `http://127.0.0.1:11338/mcp`; confirm the implementation and endpoint in the target environment. Read [references/standalone-gateway.md](references/standalone-gateway.md) for configurable paths, profiled tool schemas, response decoding, resources, and recovery commands.

The toolkit Git repository includes the locally modified gateway source at components/ida-mcp, with its own GPL-3.0-only license, UPSTREAM.json and LOCAL_CHANGES.md. This is a separate plugin installation, not a new skill. Installing these skill files does not update a running IDA plugin. Use the component's local package when the task requires this variant; an upstream latest-release URL does not contain its local fixes.

Discover the live tool inventory before using examples. A running chat can retain the old tool schemas after configuration changes. Do not send old `regions`, `queries`, or `addrs` argument shapes to new tools merely because their names look familiar. Use the installed CLI when the chat's MCP tool inventory is stale, and report that limitation.

## Approach

1. Discover the available IDA-MCP tools. Never invent tool names. Group them into database metadata, disassembly/decompilation, xrefs/callers, symbols/types, bytes/data, debugger, and mutation operations.
2. Prove the connection with a cheap read-only request. For the installed gateway, use `check_connection`, inspect `list_instances`, and pin the intended ready instance with an explicit `port` on subsequent forwarded calls. Verify its identity with `get_metadata` and `get_entry_points`. The gateway-wide `select_instance` selection is shared, so do not rely on it across concurrent clients. If no IDA tool is callable, report the exact missing capability and use the installed CLI or local static tools only when useful.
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
- The default `enable_unsafe=false` hides Python execution, patching, and debugger tools; it does not make the remaining tool set read-only. Renaming, type edits, comments, modeling, saving, opening, and closing still require task authorization. Do not enable unsafe tools just to work around a missing convenience API.
- Do not call an executable "fully unpacked" until control reaches stable original code and a fresh analysis of the dump agrees with runtime behavior.

Read [references/connection-and-analysis.md](references/connection-and-analysis.md) for connection recovery, query patterns, packing analysis, and an evidence-note template.
Read [references/ida-session-contract.md](references/ida-session-contract.md) when handing evidence to another tool or resuming analysis. Use `scripts/pc98_address.py` to convert 16-bit addresses and verify file hashes.

PC-98 调用方传入 allow_runtime_checks=false 时，不启动目标游戏、原驱动、原生消费者或模拟器验证；静态分析、编解码、画布和文件检查可继续。复用既有动态证据时保留原版本范围。双模拟器字体容器仍由 PC-98 字库模块的项目适配器构建。
