---
name: reverse-pc98-ida
description: "针对 PC-98 引擎进行 IDA 逆向、脱壳、解释器及消费者分析，形成带地址和版本证据的规格；运行对照使用调试技能。"
---

# Reverse PC-98 Game Engine


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

Recover an executable specification of the engine, not merely a list of strings or guessed opcodes.

需要自动生成静态解释器时，按[结构化 OP 规格](../build-pc98-text-toolchain/references/static-interpreter.md)交接已确认的规则优先级、参数位宽／符号／字节序、跳转基址、状态读写与事件。为每条规则关联版本绑定的地址／分析证据；尚未恢复的语义显式标为未决，再由文本工具链生成解析、CFG 和离线执行器。

PC-98 Windows 3.x／Win16 的 NE 文件先用 [NE 工具链](../build-pc98-ne-toolchain/SKILL.md) 恢复段/资源/入口/导入布局。保护模式 selector 不等于实模式 segment；Win16 的 USER/GDI、远指针和可动段需要对应加载器证据。遇 PE/LE/LX 或 OS/2 NE 不强行沿用 DOS/Windows NE 的解析规则。

需要分析盘内文件而输入为 HDI/FDI 时，先用 [PC-98 磁盘工具链](../build-pc98-disk-toolchain/SKILL.md) 提取并核对文件身份，再交给 IDA。研究引导区或扇区加载器时保留磁盘偏移映射，不把整个 payload 误标成盘内 EXE。

## Workflow

1. Preserve and hash the original program, scripts, font files, and disk image. Work on copies.
2. Identify the executable model, startup chain, overlays, memory allocation, graphics mode, font source, input, timer, and resource I/O.
3. Trace the script loader into the bytecode/text dispatcher. Recover token precedence, lengths, parameters, state, and side effects.
4. Model text, expressions, control instructions, and macro-like punctuation as separate token classes while retaining their original interleaving in a stream manifest.
5. Implement a parser that covers every byte. Unknown bytes remain explicit records; never silently classify them as text.
6. Compare a known-good original scene, a known-good translated scene, and the broken translated scene at parser-record level and at runtime state transitions.
7. Validate timing and animation paths separately from visible dialogue. A macro that draws punctuation can also advance the cursor, wait, branch, or drive an animation counter.
8. Document packer requirements: pointer updates, lengths, terminators, checksums, compression, archive layout, alignment, and total disk capacity.
9. Prove the model through byte-identical no-edit round trips, parser-boundary stability, and emulator tests at critical scenes.
10. Emit semantic event traces for original and rebuilt scenes. Compare control, cursor, wait, animation, branch, audio, and state transitions before accepting a behavioral fix.

## Non-Negotiable Checks

- Distinguish file offsets, logical script offsets, and runtime `segment:offset` addresses.
- Treat original control bytes as behavioral code. Do not replace a visible punctuation macro with a glyph until all side effects are reproduced.
- Preserve parser precedence when choosing Chinese font codes. A byte pair that is visually valid but recognized first as an opcode is unsafe.
- Diagnose missing animation or duplicated lines by comparing control-record sequences and state effects, not only decoded text.
- Keep rebuilt files within the applicable per-file, archive, and floppy-image limits.
- A lossless parser/serializer proves preservation, not that its text/metadata classification or pointer semantics are correct. Cross-check actual consumers, including indexed paths outside the visible interpreter loop.
- Bind source IDs to speaker/object selection, branch conditions, and dynamic substitutions. Stored or successfully decoded text does not establish a reachable display path.
- Reconcile old specifications with newer hash-bound counterexamples. Correct disproved assumptions explicitly; do not retain an obsolete pointer/constructor model merely because no-edit tests still pass.

Read [references/pc98-engine-method.md](references/pc98-engine-method.md) before implementing an extractor or diagnosing a localized scene. Read [references/event-trace-schema.md](references/event-trace-schema.md) when validating runtime behavior. The comparison tools now belong to [PC-98 debugging](../debug-pc98-dosbox-x/SKILL.md); this module defines their event/state semantics.

For native component harnesses, text-consumer attribution, unused resource strings, or claims about unchanged gameplay, read [references/consumers-and-native-evidence.md](references/consumers-and-native-evidence.md).

## IDA 与模块交接

需要新二进制证据时使用 [通用 IDA 技能](../ida-mcp-reverse/SKILL.md) 的当前网关、显式实例端口、身份与地址规则。复用哈希匹配的既有分析；原版、IDB、解包层和地址证据须可追溯。文本实现交给 [文本工具链](../build-pc98-text-toolchain/SKILL.md)，运行比较交给调试模块。

为游戏内置字库提供证据时，沿[取字接口契约](../build-pc98-fonts/references/embedded-fonts.md#取字接口与绘制缓冲)追踪“脚本码／转换→取字→字模缓冲→绘制”，逐调用者记录图形层／硬件文本层、码域／显示模式、字模布局、ABI 和缓冲是否被修改。核对加载时机、缓存生命周期、BSS／堆／栈与实际内存预留；追加到 EXE 文件不证明载荷运行时安全。将这些事实交给字体模块的部署规格，不把某个引擎的地址、段差或 16×16 布局推广为通用默认。

`allow_runtime_checks=false` 时仅进行静态逆向、IDB 分析和既有证据核对；即使 native_probes=true 也不启动原生探针，实际动态验证记为未执行。
