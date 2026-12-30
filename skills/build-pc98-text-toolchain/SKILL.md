---
name: build-pc98-text-toolchain
description: "构建 PC-98 文本主清单、CSV 视图、无损提取与游戏适配器写回；从逆向 OP 规格生成静态解释器，验证指针语义、控制和编码碰撞。"
---

# PC-98 文本工具链

## 执行契约

按[首读范围](../pc98-runtime/USAGE.md#agent-首读范围)复用已确认项，按需查[选项](references/options.md)。定位先用 `--text-mode address` 或 `placeholder`，校对或检查实际绘字时再取 `original`。

以已恢复的引擎解析器为提取与回写依据，按实际优先级识别控制、表达式、字面量及正文。

已恢复结构化 OP 规格时，可[生成静态解释器](references/static-interpreter.md)，导出记录、控制流图和离线事件轨迹，并将生成的适配器交给 OP 验收。

## 提取交付契约

文本模块交付源身份、适配器版本、原文索引和覆盖结论。按[完整提取契约](references/full-extraction-gate.md)核验可交接范围并记录缺口。

发现受限内容或旧排除范围过宽时，读取[分支细化审核](../localize-game-text-two-pass/references/restricted-content-scope-review.md)。按实际分支与源跨度登记逐条结论；受限记录仅保留源引用和非露骨理由，不把整页或共用资源自动排除。需要引用型清单时由项目适配器显式处理，不向要求原文/raw_hex 的通用工具填假值，也不把受限记录伪装成空行或非文字数据。

## 翻译输入与构建契约

翻译前分离正文与控制符，仅把纯正文放入可翻译字段。控制字节、参数、原位置、变量绑定和呈现作用保留在结构层，构建时由适配器按原映射或已选调整计划合并；不凭正则猜测未知引擎的控制语法。见[分离契约](references/extractor-packer-contract.md#text-and-control-separation)。

从[开工问题](../pc98-runtime/USAGE.md#技能的第一步)取得作者对 `allow_localized_adaptation` 的选择。通用 CSV、EngineAdapter 和 OP 接口逐条对应，项目结构调整另交付[源／目标映射与控制计划](../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

## 交付文件

| 文件 | 内容 |
|---|---|
| `text-manifest.json` | 主清单，保存源身份、记录、上下文及各阶段译文 |
| `text.csv` | 可编辑视图。完整布局带源字节、上下文与指纹，精简布局使用[五列和身份文件](references/minimal-csv.md) |
| `controls.json` 或 `controls.csv` | 控制记录、解码参数与作用 |
| `stream_manifest.json` | 按源顺序交错排列的文本、控制、表达式、字面量和未知跨度 |
| `op-audit.json` | 最终消费者字节、解析器版本、覆盖层及控制语义的验收结果 |

## 提取、回写与验收

1. 清点所有原始文件和有效文本来源。逐字节解析，以稳定 ID 留存偏移、长度和连续十六进制原始字节，检查范围重叠、路径和文件哈希。
2. 通过 `scripts/engine_adapter.py` 实现项目接口，用 `scripts/export_stream_records.py` 生成主清单及视图。按[提取和回写约定](references/extractor-packer-contract.md)先验证无编辑重建逐字节一致。
3. 确认稳定字码和保留序列，包括 OP、宏、表达式前缀、终止符与转义。用 `scripts/pc98_text_tool.py audit --manifest text-manifest.json` 或完整 CSV 核查映射及碰撞，传入项目保留码表和字体映射。未入表汉字、被重分配的回退码和保留字节冲突均需处理。
4. 从原跨度重建，逐字节复制未改动的控制和未知记录。用实际解析器重放最终编码，检查文字边界、控制顺序、参数和引用目标。将每条最终消费者流交给 `scripts/audit_ops.py`，生成[OP 验收报告](references/op-static-audit.md)。
5. 逐级核对记录、段、文件、归档及磁盘容量。默认沿用已确认的容量限制，扩容需要项目寻址模型支持。用 `../build-pc98-release/scripts/audit_capacity.py` 比较构建前后的完整目录，交付适配器版本及容量报告。

验证脚本打包时，另按[最终文件读回](references/op-static-audit.md#最终文件读回)检查实际落盘字节。无编辑、等长替换和变长重定位要分别记录。允许原生组件测试时，与原引擎按读取顺序逐条比对。明确报告未经过引擎验证的路径。

EXE 定长槽、指针表、压缩包和多条姓名渲染路径参见[按消费者回写](references/consumer-aware-rebuilding.md)。字库收集使用所有生效文本及适用覆盖层。

## 主清单与结构修正

先读 [版本化主清单契约](references/manifest-v2.md)。CSV 和控制表均由主清单派生，回导检查完整 ID 集、源身份和导出时的译文指纹。旧三件套必须显式迁移，不覆盖旧输入。

用 `Reference` 描述语义目标，用 `StructuralFixup` 声明地址、长度或校验字段的修正，由适配器的 `validate_fixup` 根据消费者布局核验原值、新值和目标。

启用 `enable_project_vcs` 时，主清单、工具和其他工程文件更新前后按[工程版本管理](../build-pc98-release/references/project-version-control.md)提交明确文件，不创建旧文件备份；保留不可变原始输入。禁用该开关的旧接口维持原恢复语义。

输入为 HDI/FDI 时，先通过 [PC-98 磁盘工具链](../build-pc98-disk-toolchain/SKILL.md) 得到经过验证的盘内文件；文本工具不直接把磁盘扇区当脚本。写回后交回磁盘模块组装并复核实际文件系统容量。

## 相关工具

用 [重定位与探索](references/static-interpreter.md) 校验变长脚本的地址及分支，使用[排版编辑器](references/layout-editor.md) 审定主清单派生的文稿。单段预览完成后，还要按实际清屏边界复核同屏输出。

只需要 `screen` 或 `wrap` 时可直接调用共享运行库的 `plan_tools.py`。按原始指令轨迹审计整屏，地址或占位符视图不能用作绘字输入。短输出与完整报告的使用见[按需查看](../pc98-runtime/report-views.md)。
