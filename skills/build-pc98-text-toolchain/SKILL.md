---
name: build-pc98-text-toolchain
description: "构建 PC-98 文本主清单、CSV 视图、无损提取与游戏适配器写回；从逆向 OP 规格生成静态解释器，验证指针语义、控制和编码碰撞。"
---

# Build PC-98 Text Toolchain


## 执行契约

依据[执行契约与配置](../pc98-runtime/USAGE.md)，复用用户任务、项目配置及有效上游交接。开工前集中询问主要关键契约项，当前会话已确认的项直接沿用；常规实现参数自主决定。参数说明见[本技能选项](references/options.md)，通过 `--config` 提供默认配置，命令行显式参数优先覆盖。

Build the extractor and packer from the recovered engine parser. Do not begin from a guessed text encoding.

已恢复结构化 OP 规格时，可[生成静态解释器](references/static-interpreter.md)，导出记录、控制流图和离线事件轨迹，并将生成的适配器交给 OP 验收。

## 提取交付契约

本模块负责全游戏来源盘点和完整原文提取，交付源身份、适配器版本、原文索引及覆盖结论。范围包括正文、分支、UI、姓名、片尾和图像文字，具体依据见[完整提取契约](references/full-extraction-gate.md)。关闭可能含文字的未知项及漏文后交接；未完成时说明实际缺口并继续提取。下游复用有效结论，仅在源版本或提取规则变化、发现遗漏时重新核验受影响部分。

发现受限内容或旧排除范围过宽时，读取[分支细化审核](../localize-game-text-two-pass/references/restricted-content-scope-review.md)。按实际分支与源跨度登记逐条结论；受限记录仅保留源引用和非露骨理由，不把整页或共用资源自动排除。需要引用型清单时由项目适配器显式处理，不向要求原文/raw_hex 的通用工具填假值，也不把受限记录伪装成空行或非文字数据。

## 翻译输入与构建契约

翻译前分离正文与控制符，仅把纯正文放入可翻译字段。控制字节、参数、原位置、变量绑定和呈现作用保留在结构层，构建时由适配器按原映射或已选调整计划合并；不凭正则猜测未知引擎的控制语法。见[分离契约](references/extractor-packer-contract.md#text-and-control-separation)。

翻译前向开发者明确询问 `allow_localized_adaptation`；null 是未回答，false 保持对应与控制语义，true 允许准确反映原意的本地化重排、增补和相应控制调整。具体范围与项目适配器交付见[本地化调整](../translate-pc98-text/references/translation-contract.md#localized-adaptation)。下述通用 CSV、EngineAdapter 和 OP 工具仍是严格逐条对应接口，选项不会将其变成通用多对多构建器。

## Artifact contract

- `text-manifest.json`: canonical versioned source, record, context and translation data.
- `text.csv`: a fingerprinted editable view of the manifest.
- `controls.csv` or `controls.json`: decoded control records, never editable as prose.
- `stream_manifest.json`: the complete ordered interleaving of text, control, expression, literal, and unknown records.
- an extractor, packer, parser-boundary verifier, collision audit, and no-edit round-trip test.

The full CSV retains source identity, bytes and context alongside `translation_draft`, `translation_second`, `translation_final` and notes. Select `text_csv_layout=minimal` for exactly `id,offset,translation_draft,translation_second,translation_final`; the master and companion identity file retain source data and conflict checks. Read [the five-column contract](references/minimal-csv.md) before export/import. Offsets and lengths always describe the original file; the packer reconstructs output in source order.

## Approach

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
