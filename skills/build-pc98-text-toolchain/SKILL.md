---
name: build-pc98-text-toolchain
description: "生成 PC-98 文本主清单与可编辑 CSV，提供无损脚本提取与项目适配器写回；可根据逆向整理的指令规格生成静态解释器，校验跳转指针、控制指令和中文编码冲突。"
---

# PC-98 文本提取、排版与写回工具链

## 使用前准备

按[协作流程说明](../pc98-runtime/USAGE.md#agent-首读范围)沿用已确认的工程配置，具体参数见[选项说明](references/options.md)。排查跳转或跑路线轨迹时，可先用 `--text-mode address` 或 `placeholder` 减少无关文本刷屏；做译文校对或核查屏幕实际绘字越界时再切回默认的 `original`。

脚本提取和重新打包必须严格按照逆向确认的引擎解析优先级来区分控制指令、条件表达式、原始数值与可显示正文，不能靠正则表达式硬猜未知二进制脚本里的文本边界。如果已经整理出结构化的操作码规格（`op-spec.json`），可直接用工具[生成静态解释器](references/static-interpreter.md)，自动导出文本记录、控制流图（CFG）与离线执行事件轨迹，并复用同一个规格做打包后校验。

## 全游戏提取核查与范围梳理

文本模块负责向后续翻译阶段提供原文件哈希、解析器版本、完整原文索引和提取覆盖率结论；交接前请按[全游戏提取核查说明](references/full-extraction-gate.md)确认所有剧本文件和内嵌文本来源都已清点完毕，存在未解析区域时明确列出缺口。

如果遇到受限内容，或发现旧工程曾把整段文件一刀切排除，请参照[分支范围审核说明](../localize-game-text-two-pass/references/restricted-content-scope-review.md)顺着实际分支和字节区间逐条核实：确需排除的受限条目只记录源位置引用和简要原因，不要把同文件的正常剧情或共用资源顺带整页删掉，也不要往要求真实原文与 `raw_hex` 的通用工具里填假文本或伪装成空控制指令。

## 正文与控制符分离

进入翻译前，先把内嵌控制符与纯文本拆开，只把需要翻译的台词放进可编辑字段；控制字节、操作数、原偏移、变量绑定和排版效果保留在结构数据里，等校对定稿后再按原位置（或经确认的调整方案）拼回脚本。详见[正文与控制分离说明](references/extractor-packer-contract.md#text-and-control-separation)。

开翻前按[开工前确认问题](../pc98-runtime/USAGE.md#技能的第一步)落实负责人的 `allow_localized_adaptation` 选择：常规 CSV、`EngineAdapter` 和静态校验工具处理一一对应的条目；若允许跨句调序、拆合句子或改写控制符，需由项目适配器额外提供[源到目标映射表与控制变更计划](../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

## 核心文件说明

| 文件名 | 用途 |
|---|---|
| `text-manifest.json` | 文本主清单，统一保存原文件哈希、全部解析记录、场景上下文与各阶段译文 |
| `text.csv` | 供译校编辑的表格视图；默认完整布局含原始十六进制、上下文和哈希，精简模式使用[五列 CSV 与旁路身份文件](references/minimal-csv.md) |
| `controls.json` / `controls.csv` | 控制指令记录、解码后的参数与作用说明 |
| `stream_manifest.json` | 按原文件字节顺序完整交错排列的正文、控制指令、表达式、字面量与未识别字节区间 |
| `op-audit.json` | 对重新打包生成的最终脚本做重解析比对后的静态校验报告 |

## 提取、写回与静态校验步骤

1. 清点全部原始脚本及内嵌文本文件，从头到尾逐字节完整解析，为每条记录生成稳定 ID 并保存起始偏移、字节长度和原始十六进制串（`raw_hex`），确保既无区间重叠也无漏字节。
2. 基于 `scripts/engine_adapter.py` 实现项目解析与写回接口，运行 `scripts/export_stream_records.py` 导出主清单和 CSV 视图。动手改译文前，先按[提取与写回说明](references/extractor-packer-contract.md)做一次“不改任何译文直接重新打包”的测试，确认输出与原文件逐字节完全一致。
3. 核对自定义中文字库码表与引擎保留字节（包括操作码前导字节、标点宏、表达式前缀、字符串结束符和转义字节）。运行 `scripts/pc98_text_tool.py audit --manifest text-manifest.json`（并传入项目保留码表和 `font-map.json`），提前揪出漏收录汉字、被占用码位和可能被引擎误判成控制指令的字节组合。
4. 写回译文时，未改动的控制指令和未知字节区间直接按原字节复制；生成新的脚本文件后，用同一套引擎解析器把新文件从头重读一遍，检查文本起止边界、控制指令顺序、指令参数以及所有跳转／调用目标是否仍然指向原来的逻辑记录。把每一份最终脚本交给 `scripts/audit_ops.py` 生成 [OP 静态校验报告](references/op-static-audit.md)（并按[最终文件读回说明](references/op-static-audit.md#最终文件读回)核对实际落盘文件，分别验证无修改、等长替换和变长重定位三种情况）。
5. 逐级核查单条记录、段、单文件、封包归档与磁盘分区的容量上限（用 `../build-pc98-release/scripts/audit_capacity.py` 对比构建前后的目录体积）；只有在确认引擎寻址位宽和缓冲区允许增长时才能放宽容量上限。

涉及 EXE 代码／数据段定长槽、外部指针表、压缩封包或多路姓名绘制时，请参考[按引擎读取方式写回](references/consumer-aware-rebuilding.md)。为字库收集字符时，记得把主清单终稿和所有目标覆盖层里的生效文本一并纳入。

## 主清单维护与周边工具

主清单的字段规范见[主清单 v2 说明](references/manifest-v2.md)：`text.csv` 与 `controls.json` 都是从主清单导出的派生视图，把编辑后的 CSV 导回主清单时会自动核对记录 ID 集合、原文件哈希以及导出时的基线指纹（旧版 v1 分散文件需显式运行 `migrate` 升级到新文件，不会原地覆盖旧文件）。当译文变长引起偏移移动时，在适配器中用 `Reference` 声明逻辑跳转目标，用 `StructuralFixup` 声明指针、长度或校验和字段的改动，并由 `validate_fixup` 校验修改前后确实只动了地址／长度字段。

开启 `enable_project_vcs` 后，主清单与适配器脚本的修改按[工程版本管理](../build-pc98-release/references/project-version-control.md)提交到 Git 或 SVN，不留零散备份文件；如果原始输入在 HDI/FDI 镜像里，先通过 [`build-pc98-disk-toolchain`](../build-pc98-disk-toolchain/SKILL.md) 提取出盘内脚本文件再解析，写回脚本后再交还磁盘模块打包并核对 FAT 剩余容量。

变长脚本自动重定位与多分支状态遍历见[静态解释器说明](references/static-interpreter.md)；可视化断行与窗口预览见[排版编辑器说明](references/layout-editor.md)（单条台词排好后，别忘了结合实际清屏指令做一次整屏连排检查；仅需命令行断行 `wrap` 或整屏检查 `screen` 时也可直接调用 `pc98-runtime/plan_tools.py`，但必须传入 `original` 真实文本轨迹而非占位符视图）。精简摘要与分类日志查询见[日志查看说明](../pc98-runtime/report-views.md)。
