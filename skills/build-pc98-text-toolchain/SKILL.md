---
name: build-pc98-text-toolchain
description: "构建 PC-98 文本主清单、CSV 视图、无损提取与游戏适配器写回；从逆向 OP 规格生成静态解释器，验证指针语义、控制和编码碰撞。"
---

# Build PC-98 Text Toolchain


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

Build the extractor and packer from the recovered engine parser. Do not begin from a guessed text encoding.

需要根据逆向 OP 结果自动构建静态解释器时，读取[静态解释器契约](references/static-interpreter.md)，将已确认的匹配优先级、操作数、目标基址、状态和副作用写成带证据哈希的规格，再运行 `scripts/static_interpreter.py build`。生成结果提供 EngineAdapter、控制流图与离线事件执行；未知语义明确保留，不能把生成成功或单路径运行成功当作 OP 验收或原生行为证明。

## 完整提取前，翻译全部阻塞

游戏原文必须全部提取并完成覆盖核验，才能开始任何翻译。读取[完整提取前置条件](references/full-extraction-gate.md)：先建立全游戏来源清单，覆盖正文、分支、UI、姓名、片尾、EXE/DLL 固定文字和图像内文字；未知记录可能含文字、漏文或未处理来源尚未排除时，全部翻译任务标记 blocked，原因 full-source-extraction-incomplete。不得先翻译已提取章节，也不得通过试译、本地模型、子代理或跳过校对绕过。

完整性报告必须绑定当前源身份、适配器版本与完整原文索引。已选文件的字节覆盖或无编辑往返不代表全游戏原文已提取；只有核对所有来源、关闭全部原文缺口后才向翻译及总控交接完成。期间继续原文盘点、逆向、提取、源文范围分类和静态验证。

发现受限内容或旧排除范围过宽时，读取[分支细化审核](../localize-game-text-two-pass/references/restricted-content-scope-review.md)。按实际分支与源跨度登记逐条结论；受限记录仅保留源引用和非露骨理由，不把整页或共用资源自动排除。需要引用型清单时由项目适配器显式处理，不向要求原文/raw_hex 的通用工具填假值，也不把受限记录伪装成空行或非文字数据。

## Required Artifacts

- `text-manifest.json`: canonical versioned source, record, context and translation data.
- `text.csv`: a fingerprinted editable view of the manifest.
- `controls.csv` or `controls.json`: decoded control records, never editable as prose.
- `stream_manifest.json`: the complete ordered interleaving of text, control, expression, literal, and unknown records.
- an extractor, packer, parser-boundary verifier, collision audit, and no-edit round-trip test.

The full CSV retains source identity, bytes and context alongside `translation_draft`, `translation_second`, `translation_final` and notes. Select `text_csv_layout=minimal` for exactly `id,offset,translation_draft,translation_second,translation_final`; the master and companion identity file retain source data and conflict checks. Read [the five-column contract](references/minimal-csv.md) before export/import. Offsets and lengths always describe the original file; the packer reconstructs output in source order.

## Workflow

1. Read the interpreter specification and implement token rules in exact engine precedence.
2. Inventory every source and parse every byte of each relevant resource. Export all original text before translating any of it; keep all records in the stream manifest so reconstruction is lossless. Unresolved potentially textual data keeps translation blocked.
3. Validate each CSV row against source bytes. Reject overlap, unsafe paths, raw-length mismatches, and duplicate IDs.
4. Implement encoding with a stable Unicode-to-engine map. Never reassign an existing character code when appending new glyphs.
5. Reserve every opcode, macro, expression prefix, terminator, escape, and special byte sequence before allocating font codes.
6. Re-run the real parser on every encoded translation. Reject any sequence whose tokenization differs from the intended text units.
7. Rebuild from original spans while preserving non-text semantics. Copy unchanged controls verbatim; explicitly relocate verified pointers and update lengths, compression, checksums, and archive tables. Revalidate each fixup against its intended target, not merely an in-range address.
8. Enforce per-record, segment, file, archive, and applicable storage limits. Keep conservative no-growth behavior until the adapter has established permissible growth. A directory-only source cannot prove floppy-image capacity.
9. Prove that a blank/no-edit translation rebuild is byte-identical, then prove that translated files preserve ordered control records and parser boundaries.
10. Emit an engine-adapter revision and a full-disk capacity report with the release evidence.

Use `scripts/pc98_text_tool.py` for full CSV/source validation and reserved-code candidate screening. It cannot establish OP safety. Run `scripts/audit_ops.py` on every final consumer stream as specified in [OP static acceptance](references/op-static-audit.md): encoded text must remain text, and all source controls, parameters, ordering and semantic targets must match. Missing, failed or stale evidence blocks static completion even when runtime checks or review are disabled. Standalone `pack-spans` is retired; all rebuilding uses a verified engine adapter.
Use `scripts/engine_adapter.py` as the parser/rebuilder interface and `scripts/export_stream_records.py` to turn adapter records into separated CSV/control/manifest artifacts.
Use `../build-pc98-release/scripts/audit_capacity.py` to compare original/rebuilt trees and enforce byte, allocation-unit, and maximum-growth limits before building the disk image.

Read [references/extractor-packer-contract.md](references/extractor-packer-contract.md) for schemas, parser pseudocode, collision rules, and release gates.

When text lives in EXE slots, pointer tables, compressed archives, or several runtime name/rendering paths, read [references/consumer-aware-rebuilding.md](references/consumer-aware-rebuilding.md). Include all effective text sources and locked overrides in glyph collection and release verification. Classify condition strings and binary fields from consumers before exposing them as editable prose.

## 主清单与结构修正

先读 [版本化主清单契约](references/manifest-v2.md)。CSV 和控制表均由主清单派生，回导检查完整 ID 集、源身份和导出时的译文指纹。旧三件套必须显式迁移，不覆盖旧输入。

复杂写回使用 `Reference`、`StructuralFixup` 与 `validate_fixup`：原生消费者确定稳定目标身份，适配器独立证明每项地址／长度／校验字段修正。未知记录始终逐字节保留；声明不等于验证通过。

启用 `enable_project_vcs` 时，主清单、工具和其他工程文件更新前后按[工程版本管理](../build-pc98-release/references/project-version-control.md)提交明确文件，不创建旧文件备份；保留不可变原始输入。禁用该开关的旧接口维持原恢复语义。

输入为 HDI/FDI 时，先通过 [PC-98 磁盘工具链](../build-pc98-disk-toolchain/SKILL.md) 得到经过验证的盘内文件；文本工具不直接把磁盘扇区当脚本。写回后交回磁盘模块组装并复核实际文件系统容量。
